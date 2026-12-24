"""FR : Module de traitement des nouveaux articles pour dans la table articles avec new_article = true.

EN : New article processing module for in articles table with new_article = true.

Commentaire:

created at: 2023-03-18
created by: Paulo ALVES

modified at: 2023-03-18
modified by: Paulo ALVES
"""

from django.db.models import Case, CharField, F, Q, QuerySet, Value, When
from django.db.models.functions import Concat

from apps.accountancy.models import AccountSage
from apps.articles.models import Article
from apps.book.models import Society
from apps.centers_clients.models import Maison
from apps.parameters.models import UnitChoices


def get_articles_alls(third_party_num: str | None = None) -> QuerySet:
    """Retourne l'ensemble des Articles.

    :param third_party_num: Tiers X3
    :return: queryset of dict.
    """
    queryset = Article.objects.annotate(
        str_search=Concat(
            "third_party_num",
            Value("|"),
            "reference",
            Value("|"),
            "ean_code",
            Value("|"),
            "libelle",
            Value("|"),
            "libelle_heron",
            output_field=CharField(),
        ),
        model=Concat(
            "third_party_num",
            Value(" - "),
            "reference",
            Value(" - "),
            Case(
                When(
                    Q(libelle_heron__isnull=True) | Q(libelle_heron=""),
                    then="libelle",
                ),
                default="libelle_heron",
            ),
        ),
    ).values("pk", "model")

    if third_party_num is None:
        return queryset

    return queryset.filter(third_party_num__third_party_num=third_party_num)


def get_articles(str_query: str, third_party_num: str | None = None) -> QuerySet:
    """Recherche par API des Articles.

    :param str_query: Texte à rechercher pour l'api dropdown
    :param third_party_num: Tiers X3 pour filtrer davantage
    :return: queryset of dict.
    """
    queryset = get_articles_alls()

    if third_party_num is not None:
        try:
            society = Society.objects.get(third_party_num=third_party_num)

            # Si le tiers n'est pas flagué
            # is_multi_billing (multi - fournisseurs articles) on filtre sur le tiers
            if not society.is_multi_billing:
                return queryset.filter(third_party_num=society, str_search__icontains=str_query)[
                    :50
                ]

        except Society.DoesNotExist:
            pass

    return queryset.filter(str_search__icontains=str_query)[:50]


def get_societies_alls() -> QuerySet:
    """Recherche par API des tiers.

    :return: queryset of dict.
    """
    return Society.objects.annotate(  # type: ignore[no-redef]  # alias « pk » attendu par l'API
        str_search=Concat(
            "third_party_num",
            Value("|"),
            "name",
            Value("|"),
            "immeuble",
            Value("|"),
            "adresse",
            Value("|"),
            "ville",
            Value("|"),
            "country__country_name",
            output_field=CharField(),
        ),
        pk=F("third_party_num"),
        model=Concat(
            "third_party_num",
            Value(" - "),
            "name",
            Value(" - "),
            "ville",
            Value(" - "),
            "country__country_name",
            output_field=CharField(),
        ),
    ).values("pk", "model")


def get_societies(str_query: str) -> QuerySet:
    """Recherche par API des tiers.

    :param str_query: Texte à rechercher pour l'api dropdown
    :return: queryset of dict.
    """
    queryset = get_societies_alls()

    return queryset.filter(str_search__icontains=str_query)[:50]


def get_suppliers(str_query: str) -> QuerySet:
    """Recherche par API des tiers fournisseurs.

    :param str_query: Texte à rechercher pour l'api dropdown
    :return: queryset of dict.
    """
    queryset = (
        get_societies_alls()
        .filter(is_supplier=True, str_search__icontains=str_query)
        .exclude(third_party_num__regex=r"^\d")
    )

    return queryset.order_by("third_party_num")[:50]


def get_maisons_alls() -> QuerySet:
    """Recherche par API des CCT / Maisons.

    :return: queryset of dict.
    """
    return Maison.objects.annotate(  # type: ignore[no-redef]  # alias « pk » attendu par l'API
        str_search=Concat(
            "cct",
            Value("|"),
            "third_party_num",
            Value("|"),
            "intitule",
            Value("|"),
            "immeuble",
            Value("|"),
            "adresse",
            Value("|"),
            "ville",
            Value("|"),
            "pays__country_name",
            output_field=CharField(),
        ),
        pk=F("uuid_identification"),
        model=Concat(
            "cct",
            Value(" - "),
            "intitule",
            Value(" - "),
            "adresse",
            Value(" - "),
            "ville",
            output_field=CharField(),
        ),
    ).values("pk", "model")


def get_maisons(str_query: str) -> QuerySet:
    """Recherche par API des CCT / Maisons.

    :param str_query: Texte à rechercher pour l'api dropdown
    :return: queryset of dict.
    """
    queryset = get_maisons_alls()

    return queryset.filter(str_search__icontains=str_query)[:50]


def get_maisons_in_use(str_query: str) -> QuerySet:
    """Recherche par API des CCT / Maisons des maisons non fermées ou plus utilisées.

    :param str_query: Texte à rechercher pour l'api dropdown
    :return: queryset of dict.
    """
    queryset = get_maisons_alls()

    return queryset.filter(closing_date__isnull=True, str_search__icontains=str_query)[:50]


def get_cct_in_use_active(str_query: str) -> QuerySet:
    """Recherche par API des CCT / Maisons des maisons non fermées ou inactives.

    :param str_query: Texte à rechercher pour l'api dropdown
    :return: queryset of dict.
    """
    queryset = (
        Maison.objects.annotate(  # type: ignore[no-redef]  # alias « pk » attendu par l'API
            str_search=Concat(
                "cct",
                Value("|"),
                "third_party_num",
                Value("|"),
                "intitule",
                Value("|"),
                "immeuble",
                Value("|"),
                "adresse",
                Value("|"),
                "ville",
                Value("|"),
                "pays__country_name",
                output_field=CharField(),
            ),
            pk=F("cct"),
            model=Concat(
                "cct",
                Value(" - "),
                "intitule",
                Value(" - "),
                "adresse",
                Value(" - "),
                "ville",
                output_field=CharField(),
            ),
        )
        .values("pk", "model")
        .filter(cct__active=True, closing_date__isnull=True, str_search__icontains=str_query)
    )

    return queryset[:50]


def get_unity_alls() -> QuerySet:
    """Recherche par API des Unitées.

    :return: queryset of dict.
    """
    return UnitChoices.objects.annotate(  # type: ignore[no-redef]  # alias « pk » attendu par l'API
        str_search=F("unity"),
        pk=F("num"),
        model=F("unity"),
    ).values("num", "unity")


def get_unity(str_query: str) -> QuerySet:
    """Recherche par API des Unitées.

    :param str_query: Texte à rechercher pour l'api dropdown
    :return: queryset of dict.
    """
    queryset = get_unity_alls()

    return queryset.filter(str_search__icontains=str_query)


def get_accounts_alls() -> QuerySet:
    """Recherche par API des Comptes Sage X3.

    :return: queryset of dict.
    """
    return AccountSage.objects.annotate(  # type: ignore[no-redef]  # alias « pk » attendu par l'API
        str_search=Concat(
            "account",
            Value(" - "),
            "code_plan_sage",
            output_field=CharField(),
        ),
        pk=F("uuid_identification"),
        model=Concat(
            "account",
            Value(" - "),
            "code_plan_sage",
            output_field=CharField(),
        ),
    ).values("pk", "model")


def get_account(str_query: str) -> QuerySet:
    """Recherche par API des Comptes Sage X3.

    :param str_query: Texte à rechercher pour l'api dropdown
    :return: queryset of dict.
    """
    queryset = get_accounts_alls()

    return queryset.filter(str_search__icontains=str_query)
