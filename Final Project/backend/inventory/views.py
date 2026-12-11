from django.db.models import ProtectedError
from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import ReadWritePermission, requires

from . import csv_io
from .models import Category, Department, Item, Supplier, SupplierPrice, Transaction
from .serializers import (
    CategorySerializer, DepartmentSerializer, ItemSerializer, SupplierPriceSerializer,
    SupplierSerializer, TransactionSerializer,
)
from .stock import stock_levels


class OrgScopedViewSet(viewsets.ModelViewSet):
    """Every query is limited to the caller's organization (NFR3)."""

    permission_classes = [ReadWritePermission]
    read_perm = "inventory_view"
    write_perm = "inventory_edit"
    model = None

    def org(self):
        return self.request.user.profile.organization

    def get_queryset(self):
        return self.model.objects.filter(organization=self.org())

    def perform_create(self, serializer):
        extra = {"organization": self.org()}
        if any(f.name == "created_by" for f in self.model._meta.get_fields()):
            extra["created_by"] = self.request.user
        serializer.save(**extra)

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response({"detail": "This record is used by sales or other records and cannot be deleted."},
                            status=status.HTTP_409_CONFLICT)


class DepartmentViewSet(OrgScopedViewSet):
    model = Department
    serializer_class = DepartmentSerializer
    write_perm = "team"


class CategoryViewSet(OrgScopedViewSet):
    model = Category
    serializer_class = CategorySerializer


class ItemViewSet(OrgScopedViewSet):
    model = Item
    serializer_class = ItemSerializer

    def get_queryset(self):
        qs = super().get_queryset().select_related("category")
        if self.request.query_params.get("active") == "1":
            qs = qs.filter(is_active=True)
        return qs

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if self.request.method == "GET":
            ctx["stock_levels"] = stock_levels(self.org())
        return ctx


    def perform_create(self, serializer):
        super().perform_create(serializer)
        from intelligence import market  # wake the market agent so a new item is researched right away
        market.wake()


class SupplierViewSet(OrgScopedViewSet):
    model = Supplier
    serializer_class = SupplierSerializer


class SupplierPriceViewSet(OrgScopedViewSet):
    model = SupplierPrice
    serializer_class = SupplierPriceSerializer

    def get_queryset(self):
        qs = super().get_queryset().select_related("item", "supplier")
        params = self.request.query_params
        if params.get("item"):
            qs = qs.filter(item_id=params["item"])
        if params.get("supplier"):
            qs = qs.filter(supplier_id=params["supplier"])
        return qs[: int(params.get("limit", 500))] if self.action == "list" else qs


class TransactionViewSet(OrgScopedViewSet):
    model = Transaction
    serializer_class = TransactionSerializer

    def get_queryset(self):
        qs = super().get_queryset().select_related("item", "supplier", "department")
        params = self.request.query_params
        if params.get("kind"):
            qs = qs.filter(kind=params["kind"])
        if params.get("item"):
            qs = qs.filter(item_id=params["item"])
        if params.get("from"):
            qs = qs.filter(date__gte=params["from"])
        if params.get("to"):
            qs = qs.filter(date__lte=params["to"])
        return qs[: int(params.get("limit", 300))] if self.action == "list" else qs


# ----------------------------------------------------------------------------- #
# CSV import (FR4, FR5) and export (FR20)
# ----------------------------------------------------------------------------- #
class ImportView(APIView):
    permission_classes = [requires("import_export")]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, kind):
        if kind not in csv_io.IMPORTERS:
            return Response({"detail": "Unknown import type."}, status=status.HTTP_404_NOT_FOUND)
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"detail": "Choose a CSV file."}, status=status.HTTP_400_BAD_REQUEST)
        commit = str(request.data.get("commit", "")).lower() in ("1", "true", "yes")
        result = csv_io.run_import(kind, upload.read(), request.user, commit=commit)
        code = status.HTTP_200_OK if not result["errors"] else status.HTTP_400_BAD_REQUEST
        return Response(result, status=code)


class TemplateView(APIView):
    permission_classes = [requires("import_export")]

    def get(self, request, kind):
        if kind not in csv_io.IMPORTERS:
            return Response({"detail": "Unknown import type."}, status=status.HTTP_404_NOT_FOUND)
        return _csv_response(f"{kind}_template.csv", csv_io.template(kind))


class ExportView(APIView):
    permission_classes = [requires("import_export")]

    def get(self, request, kind):
        if kind not in csv_io.EXPORTERS:
            return Response({"detail": "Unknown export type."}, status=status.HTTP_404_NOT_FOUND)
        return _csv_response(f"{kind}.csv", csv_io.EXPORTERS[kind](request.user.profile.organization))


def _csv_response(filename: str, text: str) -> HttpResponse:
    # UTF-8 with BOM so Excel shows Bangla text correctly
    response = HttpResponse("﻿" + text, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
