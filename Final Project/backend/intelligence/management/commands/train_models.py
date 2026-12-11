import json

from django.conf import settings
from django.core.management.base import BaseCommand

from intelligence.ml.registry import train_and_save


class Command(BaseCommand):
    help = "Train the demand and price models on synthetic data and save them with their evaluation."

    def add_arguments(self, parser):
        parser.add_argument("--series", type=int, default=500, help="Number of synthetic series per model")
        parser.add_argument("--seed", type=int, default=42)

    def handle(self, *args, **opts):
        self.stdout.write("Generating synthetic data and training models (about 30 seconds)...")
        card = train_and_save(n_series=opts["series"], seed=opts["seed"],
                              model_dir=getattr(settings, "ACE_MODEL_DIR", None))
        d, p = card["demand"], card["price"]
        self.stdout.write(self.style.SUCCESS("Models saved."))
        self.stdout.write(
            f"Demand error (WAPE, next month): gradient boosting {d['wape_gradient_boosting']:.1%} vs "
            f"3-month moving average {d['wape_moving_average_3']:.1%} "
            f"({d['improvement_vs_moving_average_pct']}% better); 80% range coverage {d['interval_80_coverage']:.0%}")
        self.stdout.write(
            f"Price error (3 months ahead, % points): gradient boosting {p['mae_pct_points_gradient_boosting_h3']} vs "
            f"no-change {p['mae_pct_points_no_change_h3']}; direction accuracy "
            f"{p['direction_accuracy_h3_moves_over_3pct']}")
        for org in card.get("personalization", {}).get("organizations", []):
            self.stdout.write(f"  {org['organization']}: MAE {json.dumps(org['mae'])}, "
                              f"learned factor {org['learned_factor']} (true {org['true_habit']})")
