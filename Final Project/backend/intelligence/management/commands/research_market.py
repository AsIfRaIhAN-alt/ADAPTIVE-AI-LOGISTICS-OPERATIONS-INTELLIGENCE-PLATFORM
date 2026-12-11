from django.core.management.base import BaseCommand

from intelligence import market


class Command(BaseCommand):
    help = "Run the market agent once now: download the newest TCB report and update watched items."

    def handle(self, *args, **opts):
        report = market.latest_report(refresh=True)
        if report is None:
            self.stdout.write(self.style.ERROR(market._status["tcb_error"] or "TCB report could not be downloaded."))
        else:
            self.stdout.write(f"TCB report: {report.rows.get('report_date')} ({len(report.rows.get('items', []))} commodities)")
        done = market.run_cycle()
        self.stdout.write(self.style.SUCCESS(f"Updated {done} item(s)."))
