from django.utils.translation import gettext_lazy

OUTPUT_FORMATS = [
    ("html", gettext_lazy("wyświetl w przeglądarce")),
    ("xlsx", "Microsoft Excel (XLSX)"),
]

OUTPUT_FORMATS_WITH_PDF = OUTPUT_FORMATS + [
    ("pdf", "Portable Document Format (PDF)"),
]
