"""Forms des rfa ClientExclusion."""

from typing import cast

from django import forms

from apps.core.bin.typing_helpers import required
from apps.parameters.forms.forms_django.const_forms import SELECT_FLUIDE_DICT
from apps.rfa.models import ClientExclusion


class ClientExclusionForm(forms.ModelForm):
    """Form pour les exclusions des clients."""

    use_required_attribute = False

    def __init__(self, *args, **kwargs):
        """Charge le cct avec le client : une seule requête pour toute la liste."""
        super().__init__(*args, **kwargs)
        field = cast(forms.ModelChoiceField, self.fields["cct"])
        field.queryset = required(field.queryset, "liste des clients").select_related("cct")

    class Meta:
        """class Meta."""

        model = ClientExclusion
        fields = ("cct",)
        widgets = {
            "cct": forms.Select(attrs=SELECT_FLUIDE_DICT),
        }


class DeleteClientExclusionForm(forms.ModelForm):
    """Form pour la suppression des exclusions des clients."""

    # Le champ id (AutoField) n'est pas généré par le ModelForm : déclaré pour valider l'existence
    id = forms.ModelChoiceField(queryset=ClientExclusion.objects.all())

    class Meta:
        """class Meta."""

        model = ClientExclusion
        fields = ("id",)
