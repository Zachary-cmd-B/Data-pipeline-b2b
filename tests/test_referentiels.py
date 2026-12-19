from data_pipeline.referentiels import effectif_min, libelle_tranche, tranches_au_moins


def test_effectif_min() -> None:
    assert effectif_min("11") == 10
    assert effectif_min("NN") is None
    assert effectif_min(None) is None


def test_libelle() -> None:
    assert libelle_tranche("53") == "10 000 salariés et plus"
    assert libelle_tranche("ZZ") is None


def test_tranches_au_moins() -> None:
    assert tranches_au_moins(10000) == ["53"]
    assert tranches_au_moins(0)[0] == "00"
