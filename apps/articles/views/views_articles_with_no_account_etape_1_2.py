# pylint: disable=E0401,W0702
"""
Views des Articles sans comptes comptables
"""
import pendulum
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.shortcuts import render, redirect, reverse

from heron.loggers import LOGGER_EXPORT_EXCEL
from apps.core.functions.functions_http_response import response_file, CONTENT_TYPE_EXCEL
from apps.core.functions.functions_http import get_pagination_buttons
from apps.articles.excel_outputs.output_excel_articles_without_account_list import (
    excel_liste_articles_without_account,
)
from apps.centers_purchasing.bin.update_account_article import (
    set_update_articles_confict_account,
    update_axes_edi,
)
from apps.centers_purchasing.sql_files.sql_elements import articles_acuitis_without_accounts
from apps.edi.models import EdiImport


# ECRANS DES ARTICLES SANS COMPTES COMPTABLES EN ACHATS ET VENTES ==================================
def articles_without_account_list(request):
    """Affichage de tous les articles qui n'ont pas de comptes comptables X3, présents
    dans les imports
    """
    page = request.GET.get("page")

    if page is None:
        # Mise à jour des articles de la table edi_ediimport avec les axes de la table articles
        update_axes_edi()

    limit = 100
    articles_without_account_queryset = EdiImport.objects.raw(articles_acuitis_without_accounts)

    if page is None and articles_without_account_queryset:
        # La création parcourt tous les articles : on ne la lance que s'il manque des comptes
        set_update_articles_confict_account()
        articles_without_account_queryset = EdiImport.objects.raw(
            articles_acuitis_without_accounts
        )

    # print(str(articles_without_account_queryset.query))
    paginator = Paginator(articles_without_account_queryset, limit)

    try:
        articles = paginator.page(page)
    except PageNotAnInteger:
        articles = paginator.page(1)
    except EmptyPage:
        articles = paginator.page(paginator.num_pages)

    context = {
        "articles": articles,
        "pagination": get_pagination_buttons(
            articles.number, paginator.num_pages, nbre_boutons=5, position_color="cadetblue"
        ),
        "num_items": paginator.count,
        "num_pages": paginator.num_pages,
        "start_index": (articles.start_index() - 1) if articles.start_index() else 0,
        "end_index": articles.end_index(),
        "titre_table": "1.2 - Articles sans comptes",
        # "url_validation": reverse("articles:articles_new_validation"),
        "url_redirect": reverse("articles:articles_without_account_list"),
    }
    return render(request, "articles/articles_without_account.html", context=context)


def articles_without_account_export_list(_):
    """
    Export Excel de la liste des Sociétés
    :param _: Request Django
    :return: response_file
    """
    try:
        today = pendulum.now()
        file_name = (
            f"LISTING_DES_ARTICLES_SANS_COMPTES_{today.format('Y_M_D')}_{today.int_timestamp}.xlsx"
        )

        return response_file(excel_liste_articles_without_account, file_name, CONTENT_TYPE_EXCEL)

    except:
        print('exception("view : articles_without_account_export_list")')
        LOGGER_EXPORT_EXCEL.exception("view : articles_without_account_export_list")

    return redirect(reverse("articles:articles_without_account_list"))


def update_articles_without_account(request):
    """Import de tous les articles qui n'ont pas de comptes comptables X3"""
    from apps.articles.imports.articles_without_account import import_articles_without_account
    messages_errors = ""
    messages_ok = ""

    if request.method == "POST":
        try:
            messages_errors, messages_ok = import_articles_without_account()

        except Exception as error:
            print('exception("view : update_articles_without_account")')
            LOGGER_EXPORT_EXCEL.exception(f"view : update_articles_without_account\n\n{error!r}")

    context = {
        "titre_table": "Import des articles sans comptes",
        "messages_errors": messages_errors,
        "messages_ok": messages_ok,
    }

    return render(request, "articles/import_articles_without_account.html", context=context)
