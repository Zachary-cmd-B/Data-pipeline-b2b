import httpx
import pytest
from sqlalchemy import Engine, func, select

from data_pipeline.config import Settings
from data_pipeline.database import get_session_factory
from data_pipeline.etl import SearchQuery, load, main, run_pipeline, transform
from data_pipeline.models import Entreprise
from data_pipeline.schemas import EntrepriseIn
from tests.sample import entreprise, page

QUERY_69 = SearchQuery(departement="69", section="F")


def mock_client(*responses: httpx.Response, seen: list[httpx.Request] | None = None) -> httpx.Client:
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return queue.pop(0)

    return httpx.Client(transport=httpx.MockTransport(handler))


def ok(payload: dict) -> httpx.Response:
    return httpx.Response(200, json=payload)


def count(engine: Engine) -> int:
    with get_session_factory(engine)() as s:
        return s.scalar(select(func.count()).select_from(Entreprise))


# --- Transform -------------------------------------------------------------


def test_flatten_source_record() -> None:
    e = EntrepriseIn.from_source(entreprise())
    assert (e.siren, e.nom, e.commune, e.departement) == (
        "552100554",
        "BATI RHONE CONSTRUCTION",
        "LYON",
        "69",
    )
    assert (e.code_naf, e.section_naf, e.tranche_effectif, e.effectif_min) == ("41.20A", "F", "12", 20)
    assert e.latitude == pytest.approx(45.7603)
    assert (e.chiffre_affaires, e.annee_finances) == (3_500_000, 2024)  # dernière année publiée


def test_non_employer_and_missing_finances() -> None:
    e = EntrepriseIn.from_source(entreprise(tranche_effectif_salarie="NN", finances=None))
    assert e.tranche_effectif is None and e.effectif_min is None
    assert e.chiffre_affaires is None and e.annee_finances is None


def test_zero_revenue_means_not_published() -> None:
    e = EntrepriseIn.from_source(entreprise(finances={"2024": {"ca": 0, "resultat_net": 0}}))
    assert e.chiffre_affaires is None
    assert e.annee_finances == 2024


def test_personal_data_is_not_kept() -> None:
    assert "dirigeants" not in EntrepriseIn.from_source(entreprise()).model_dump()


def test_transform_excludes_non_diffusible_and_out_of_zone() -> None:
    items = [
        entreprise(),
        entreprise(siren="100000002", statut_diffusion="P"),
        entreprise(siren="100000003", siege={"departement": "75"}),
        entreprise(siren="pas-un-siren"),
    ]
    valides, rejetes, exclus = transform(items, QUERY_69)
    assert [e.siren for e in valides] == ["552100554"]
    assert rejetes == 1
    assert exclus == {"diffusion_restreinte": 1, "siege_hors_departement": 1}


def test_opposition_is_kept_as_a_flag() -> None:
    items = [entreprise(), entreprise(siren="100000001", opposition_diffusion_commerciale=True)]
    valides, _, exclus = transform(items, QUERY_69)
    assert [(e.siren, e.opposition_prospection) for e in valides] == [
        ("552100554", False),
        ("100000001", True),
    ]
    assert exclus == {}


def test_opposition_null_means_not_opposed() -> None:
    assert (
        EntrepriseIn.from_source(entreprise(opposition_diffusion_commerciale=None)).opposition_prospection
        is False
    )


# --- Query -----------------------------------------------------------------


def test_query_params() -> None:
    params = SearchQuery(departement="69", section="f", effectif_min=50).to_params()
    assert params["departement"] == "69"
    assert params["section_activite_principale"] == "F"
    assert params["etat_administratif"] == "A"
    assert params["tranche_effectif_salarie"].split(",")[0] == "21"  # 50 à 99 salariés
    assert "11" not in params["tranche_effectif_salarie"]


def test_query_requires_a_criterion() -> None:
    with pytest.raises(ValueError, match="au moins un critère"):
        SearchQuery().to_params()


# --- Pipeline complet ------------------------------------------------------


def test_pipeline_paginates_and_loads(settings: Settings, engine: Engine) -> None:
    seen: list[httpx.Request] = []
    client = mock_client(
        ok(page([entreprise()], page=1, total_pages=2)),
        ok(
            page(
                [
                    entreprise(
                        siren="400000004", nom_complet="AUTRE SA", opposition_diffusion_commerciale=True
                    )
                ],
                page=2,
                total_pages=2,
            )
        ),
        seen=seen,
    )
    report = run_pipeline(QUERY_69, settings, client, engine)
    assert (report.extraits, report.valides, report.opposees, report.charges) == (2, 2, 1, 2)
    assert count(engine) == 2
    assert [r.url.params["page"] for r in seen] == ["1", "2"]
    assert seen[0].url.path == "/search"


def test_pipeline_respects_max_pages(settings: Settings, engine: Engine) -> None:
    client = mock_client(ok(page([entreprise()], page=1, total_pages=50)))
    report = run_pipeline(SearchQuery(departement="69", max_pages=1), settings, client, engine)
    assert report.charges == 1


def test_pipeline_is_idempotent_and_updates(settings: Settings, engine: Engine) -> None:
    run_pipeline(QUERY_69, settings, mock_client(ok(page([entreprise()]))), engine)
    updated = entreprise(tranche_effectif_salarie="21")
    run_pipeline(QUERY_69, settings, mock_client(ok(page([updated, updated]))), engine)  # doublon inclus
    assert count(engine) == 1
    with get_session_factory(engine)() as s:
        assert s.get(Entreprise, "552100554").effectif_min == 50


def test_pipeline_retries_on_rate_limit(settings: Settings, engine: Engine) -> None:
    client = mock_client(
        httpx.Response(429, headers={"Retry-After": "0"}),
        ok(page([entreprise()])),
    )
    assert run_pipeline(QUERY_69, settings, client, engine).charges == 1


def test_pipeline_fails_after_retries(settings: Settings, engine: Engine) -> None:
    s = settings.model_copy(update={"http_max_retries": 0})
    with pytest.raises(httpx.HTTPStatusError):
        run_pipeline(QUERY_69, s, mock_client(httpx.Response(500)), engine)
    assert count(engine) == 0


def test_pipeline_rejects_unexpected_payload(settings: Settings, engine: Engine) -> None:
    with pytest.raises(ValueError, match="results"):
        run_pipeline(QUERY_69, settings, mock_client(ok({"erreur": "x"})), engine)


def test_load_empty_list_is_noop(engine: Engine) -> None:
    assert load([], engine) == 0


# --- Point d'entrée --------------------------------------------------------


def test_main_parses_cli_arguments(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    import data_pipeline.etl as etl

    captured: list[SearchQuery] = []
    monkeypatch.setattr(etl, "get_settings", lambda: settings)
    monkeypatch.setattr(etl, "run_pipeline", lambda q, _s: captured.append(q))
    assert main(["--departement", "69", "--section", "F", "--effectif-min", "10", "--max-pages", "3"]) == 0
    assert captured == [SearchQuery(departement="69", section="F", effectif_min=10, max_pages=3)]


def test_main_returns_error_without_criterion(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    import data_pipeline.etl as etl

    monkeypatch.setattr(etl, "get_settings", lambda: settings)
    assert main([]) == 1


def test_main_returns_error_code_on_http_failure(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    import data_pipeline.etl as etl

    def boom(_q: SearchQuery, _s: Settings) -> None:
        raise httpx.ConnectError("source injoignable")

    monkeypatch.setattr(etl, "get_settings", lambda: settings)
    monkeypatch.setattr(etl, "run_pipeline", boom)
    assert main(["--departement", "69"]) == 1
