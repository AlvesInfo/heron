"""Module context_processors de django, pour alimenter l'ensemble des templates.

Date de création : 02/11/2019
Créateur : Paulo ALVES
Date de modification : 02/11/2019
Correcteur : Paulo ALVES.
"""

import contextlib
from collections import OrderedDict
from collections.abc import Iterable

from django.conf import settings
from django.contrib.auth.models import Group
from django.contrib.sites.models import Site
from django.db.models import Q
from django.utils import timezone

from apps.core.bin.notifications import get_unread_count
from apps.edi.models import EdiValidation
from apps.users.models import AuthGroupName


def debug(_):
    """Retourne l'indicateur DEBUG pour les gabarits."""
    return {"environnement_debug": settings.DEBUG}


def title(request):
    """Retourne le dictionnaire de context avec le titre de l'application.

    :param request: object request
    :return: context dict.
    """
    dic = {}

    if request:
        dic = {"title": "HERON"}

    return dic


def user_group(request):
    """Retourne le dictionnaire de context du groupe auquel appartient l'user.

    :param request: object request
    :return: context dict.
    """
    return {"user_group": tuple(request.user.groups.values_list("name", flat=True))}


def groups_processor(request):
    """Retourne le dictionnaire de context du nom des groupes.

    :param request: object request
    :return: context dict.
    """
    dic: dict[str, list] = {"groups": []}

    if request:
        rows_groupes = Group.objects.all().values_list("name")
        groupes = [r[0] for r in rows_groupes]
        dic = {"groups": groupes}
    return dic


def groupes_processor(request):
    """Retourne le dictionnaire de context des groupes auquel appartient l'user.

    :param request: object request
    :return: context dict.
    """
    rows_groupes: Iterable[tuple[str, str]]

    if request.user.is_superuser:
        rows_groupes = AuthGroupName.objects.exclude(group__name__iexact="Admin").values_list(
            "group__name", "group_name"
        )

    elif str(request.user) == "AnonymousUser":
        rows_groupes = []

    else:
        rows_groupes = (
            AuthGroupName.objects.filter(group__user=request.user)
            .exclude(group__name__iexact="Admin")
            .values_list("group__name", "group_name")
        )

    groupes = dict(rows_groupes)
    groupes = OrderedDict(sorted(groupes.items(), key=lambda t: t[1]))
    return {"groupes": groupes}


def in_acuitis(request):
    """Retoune True si l'user appartient à la centrale fille Acuitis.

    :param request: request au sens django
    :return: bool.
    """
    centers_list = []

    # 'AnonymousUser' object has no attribute 'code_child_center'
    with contextlib.suppress(AttributeError):
        centers_list = request.user.code_child_center.split("|")

    return {"in_acuitis": "ACF" in centers_list or "*" in centers_list}


def in_ari(request):
    """Retoune True si l'user appartient à la centrale fille ARI.

    :param request: request au sens django
    :return: bool.
    """
    centers_list = []

    # 'AnonymousUser' object has no attribute 'code_child_center'
    with contextlib.suppress(AttributeError):
        centers_list = request.user.code_child_center.split("|")

    return {"in_ari": "ARI" in centers_list or "*" in centers_list}


def in_do(request):
    """Retoune True si l'user appartient à la centrale fille ARI.

    :param request: request au sens django
    :return: bool.
    """
    centers_list = []

    # 'AnonymousUser' object has no attribute 'code_child_center'
    with contextlib.suppress(AttributeError):
        centers_list = request.user.code_child_center.split("|")

    return {"in_do": "DO" in centers_list or "*" in centers_list}


def in_ga(request):
    """Retoune True si l'user appartient à la centrale fille Grand Audition.

    :param request: request au sens django
    :return: bool.
    """
    centers_list = []

    # 'AnonymousUser' object has no attribute 'code_child_center'
    with contextlib.suppress(AttributeError):
        centers_list = request.user.code_child_center.split("|")

    return {"in_ga": "GAF" in centers_list or "*" in centers_list}


def in_maa(request):
    """Retoune True si l'user appartient à la centrale fille MAA.

    :param request: request au sens django
    :return: bool.
    """
    centers_list = []

    # 'AnonymousUser' object has no attribute 'code_child_center'
    with contextlib.suppress(AttributeError):
        centers_list = request.user.code_child_center.split("|")

    return {"in_maa": "MAA" in centers_list or "*" in centers_list}


def in_unisson(request):
    """Retoune True si l'user appartient à la centrale fille Unisson.

    :param request: request au sens django
    :return: bool.
    """
    centers_list = []

    # 'AnonymousUser' object has no attribute 'code_child_center'
    with contextlib.suppress(AttributeError):
        centers_list = request.user.code_child_center.split("|")

    return {"in_unisson": "UNI" in centers_list or "*" in centers_list}


def date_du_jour(request):
    """Retourne le dictionnaire de context la date du jour.

    :param request: object request
    :return: context dict.
    """
    dic = {}

    if request:
        dic = {"date_du_jour": timezone.localdate()}

    return dic


def annee_du_jour(request):
    """Retourne le dictionnaire de context l'année de la date du jour.

    :param request: object request
    :return: context dict.
    """
    dic = {}

    if request:
        dic = {"annee_du_jour": timezone.localdate().year}

    return dic


def domain_site(request):
    """Retourne le domaine du site, avec le schéma de la requête (http ou https).

    :return: context dict.
    """
    return {"domain_site": f"{request.scheme}://{Site.objects.get_current().domain}"}


def domain_debug(_):
    """Retourne le domaine du site.

    :return: context dict.
    """
    return {"domain_debug": settings.DOMAIN_DEBUG}


def user_paulo(request):
    """Retourne si l'user est paulo."""
    try:
        user_mail = request.user.email
    except AttributeError:
        user_mail = ""

    return {"user_paulo": user_mail == "paulo@alves.ovh"}


def type_of_base(_):
    """Retourne le texte si l'on est dans la base de test formation."""
    return {"type_of_base": settings.TYPE_OF_BASE}


def unread_notifications_count(request):
    """Retourne le nombre de notifications non lues pour le badge cloche."""
    if not request.user.is_authenticated:
        return {"unread_notifications_count": 0}

    return {"unread_notifications_count": get_unread_count(request.user)}


def billing_period(request):
    """Retourne la période de facturation en cours, affichée dans la barre de menu."""
    if not request.user.is_authenticated:
        return {"billing_period": None}

    return {
        "billing_period": EdiValidation.objects.filter(Q(final=False) | Q(final__isnull=True))
        .order_by("-id")
        .values_list("billing_period", flat=True)
        .first()
    }
