"""Tests de l'écran 1.2 - Articles sans comptes"""
from datetime import date
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.accountancy.models import AccountSage, SectionSage, VatSage
from apps.articles.models import Article, ArticleAccount
from apps.articles.views import views_articles_with_no_account_etape_1_2 as views
from apps.centers_purchasing.models import AccountsAxeProCategory
from apps.edi.models import EdiImport
from apps.parameters.models import Category


@pytest.fixture
def logged(client, db):
    """Client connecté, sans les clés étrangères des référentiels inutiles à l'écran"""
    client.force_login(
        get_user_model().objects.create(
            username="comptes", email="comptes@example.com", is_active=True, is_superuser=True
        )
    )
    with connection.cursor() as cursor:
        cursor.execute("set local session_replication_role = replica")
    return client


@pytest.fixture
def category(db):
    """Grande catégorie des articles"""
    return Category.objects.create(code="T1", name="Test", ranking=999, slug_name="test")


@pytest.fixture
def axe_pro(logged):
    """Section PRO des articles"""
    return SectionSage.objects.create(axe_id="PRO", section="DIV").uuid_identification


def add_imported_article(reference, category, axe_pro):
    """Article complet, présent sur une ligne d'achat de l'import"""
    axes = {
        f"axe_{axe}_id": axe_pro for axe in ("bu", "prj", "pro", "pys", "rfa")
    }
    # bulk_create : Article.save() cherche les axes par défaut
    Article.objects.bulk_create(
        [
            Article(
                third_party_num_id="ETUI001", reference=reference, big_category=category, **axes
            )
        ]
    )
    EdiImport.objects.create(
        uuid_identification=uuid4(),
        flow_name="Edi",
        third_party_num="ETUI001",
        reference_article=reference,
        invoice_number=reference,
        invoice_date=date(2026, 9, 15),
        code_center="ACF",
        vat_id="001",
        big_category=category,
        **axes,
    )
    return Article.objects.get(reference=reference)


def add_account_rule(category, axe_pro):
    """Comptes à créer pour la catégorie et l'axe PRO"""
    VatSage.objects.create(vat="001", auuid=uuid4())
    purchase, sale = (
        AccountSage.objects.create(code_plan_sage="FRA", account=account)
        for account in ("607", "707")
    )
    AccountsAxeProCategory.objects.create(
        child_center_id="ACF",
        big_category=category,
        axe_pro_id=axe_pro,
        vat_id="001",
        purchase_account=purchase,
        sale_account=sale,
    )


def test_missing_accounts_are_created_then_nothing_runs(logged, category, axe_pro, monkeypatch):
    """Les comptes manquants sont créés à l'ouverture, la création n'est pas relancée ensuite"""
    article = add_imported_article("REF-1", category, axe_pro)
    add_account_rule(category, axe_pro)
    url = reverse("articles:articles_without_account_list")

    assert logged.get(url).context["num_items"] == 0
    account = ArticleAccount.objects.get(article=article.uuid_identification)
    assert (account.purchase_account, account.sale_account) == ("607", "707")

    monkeypatch.setattr(
        views, "set_update_articles_confict_account", lambda: pytest.fail("création relancée")
    )
    assert logged.get(url).context["num_items"] == 0


def test_lines_without_rule_stay_listed_without_query_per_line(logged, category, axe_pro):
    """Sans règle de compte les articles restent affichés, sans requête par ligne"""
    url = reverse("articles:articles_without_account_list")
    counts = []

    for number in range(3):
        add_imported_article(f"REF-{number}", category, axe_pro)
        with CaptureQueriesContext(connection) as queries:
            response = logged.get(url)
        assert response.context["num_items"] == number + 1
        assert f"REF-{number}" in response.content.decode()
        counts.append(len(queries))

    # La première page chargée peut remplir des caches : on compare les suivantes
    assert counts[1] == counts[2]
