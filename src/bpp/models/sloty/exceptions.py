class CannotAdapt(Exception):
    pass


class PracaNiepunktowana(CannotAdapt):
    """Praca ma 0 punktów MNiSW — nie ma czego dzielić na dyscypliny (FD#645).

    Podklasa ``CannotAdapt``: dla kodu liczącego sloty i cache punktacji to
    wciąż „rekord bez slotów” (zachowanie bez zmian). Odróżniamy ją tylko po
    to, żeby redaktor zamiast czerwonego błędu dopasowania zobaczył
    ostrzeżenie, że praca nie jest punktowana — np. podręcznik, który nie jest
    monografią naukową w rozumieniu rozporządzenia.
    """
