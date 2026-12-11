from django import forms

from .models import Address


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = [
            'address_line_1',
            'address_line_2',
            'city',
            'state',
            'postal_code',
            'country',
        ]
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["address_line_1"].widget.attrs["class"] = "border-1 border-white"
        self.fields["address_line_2"].widget.attrs["class"] = "border-1 border-white"
        self.fields["city"].widget.attrs["class"] = "border-1 border-white"
        self.fields["state"].widget.attrs["class"] = "border-1 border-white"
        self.fields["postal_code"].widget.attrs["class"] = "border-1 border-white"
        self.fields["country"].widget.attrs["class"] = "bg-[#2F9599] border-1 border-white"
