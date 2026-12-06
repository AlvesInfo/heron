"""Tests du décorateur close_thread_db_connections."""

import threading
from unittest import mock

from apps.core.functions import functions_postgresql
from apps.core.functions.functions_postgresql import close_thread_db_connections


def test_ferme_les_connexions_dans_un_thread_meme_en_cas_d_erreur():
    @close_thread_db_connections
    def cible():
        raise ValueError

    with mock.patch.object(functions_postgresql, "connections") as connections:
        thread = threading.Thread(target=cible, daemon=True)
        with mock.patch.object(threading, "excepthook"):
            thread.start()
            thread.join()

    connections.close_all.assert_called_once_with()


def test_sans_effet_dans_le_thread_principal():
    with mock.patch.object(functions_postgresql, "connections") as connections:
        assert close_thread_db_connections(lambda valeur: valeur)(3) == 3

    connections.close_all.assert_not_called()
