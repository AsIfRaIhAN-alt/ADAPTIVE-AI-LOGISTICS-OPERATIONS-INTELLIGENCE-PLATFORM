from django.apps import AppConfig


class IntelligenceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "intelligence"

    def ready(self):
        from . import market
        market.bootstrap_if_needed()  # starts the market agent only inside "manage.py runserver"
