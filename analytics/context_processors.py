from django.contrib.auth import get_user_model

from .models import DatasetImport, Delivery, Match, Player, PredictionRecord, Season, Team, Venue


def admin_summary(request):
    if not request.path.startswith('/admin/'):
        return {}
    return {
        'admin_summary': {
            'matches': Match.objects.count(),
            'deliveries': Delivery.objects.count(),
            'teams': Team.objects.count(),
            'players': Player.objects.count(),
            'venues': Venue.objects.count(),
            'seasons': Season.objects.count(),
            'imports': DatasetImport.objects.count(),
            'predictions': PredictionRecord.objects.count(),
            'users': get_user_model().objects.count(),
        }
    }
