from django.core.management.base import BaseCommand, CommandError

from analytics.ml import train_outcome_model


class Command(BaseCommand):
    help = 'Train and persist the historical match outcome model.'

    def handle(self, *args, **options):
        try:
            metrics = train_outcome_model()
        except (ValueError, ImportError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f'Model trained: {metrics}'))
