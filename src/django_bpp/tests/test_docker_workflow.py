"""Kontrakty workflow-ow CI i Dockerfile (obrazy oficjalne + test-runner)."""

from pathlib import Path

import yaml

WORKFLOW_PATH = (
    Path(__file__).resolve().parents[3]
    / ".github"
    / "workflows"
    / "build-docker-images.yml"
)
REFRESH_BASELINE_WORKFLOW_PATH = (
    Path(__file__).resolve().parents[3]
    / ".github"
    / "workflows"
    / "refresh-baseline.yml"
)
TESTS_WORKFLOW_PATH = (
    Path(__file__).resolve().parents[3] / ".github" / "workflows" / "tests.yml"
)
RELEASE_CANDIDATE_WORKFLOW_PATH = (
    Path(__file__).resolve().parents[3]
    / ".github"
    / "workflows"
    / "release-candidate.yml"
)
PUBLISH_WORKFLOW_PATH = (
    Path(__file__).resolve().parents[3]
    / ".github"
    / "workflows"
    / "publish-docker-images.yml"
)
DOCKERFILE_PATH = (
    Path(__file__).resolve().parents[3] / "docker" / "bpp_base" / "Dockerfile"
)
BAKE_PATH = Path(__file__).resolve().parents[3] / "docker-bake.hcl"


def test_docker_workflow_uruchamia_sie_tylko_jawnie():
    workflow = WORKFLOW_PATH.read_text(encoding="utf-8")
    triggers = workflow.split("\non:\n", maxsplit=1)[1].split(
        "\npermissions:\n", maxsplit=1
    )[0]

    assert "  workflow_dispatch:" in triggers
    assert "  workflow_call:" in triggers
    assert "  pull_request:" not in triggers
    assert "  push:" not in triggers


def test_docker_workflow_nie_ma_pustego_jobu_guard():
    workflow = WORKFLOW_PATH.read_text(encoding="utf-8")
    jobs = workflow.split("\njobs:\n", maxsplit=1)[1]

    assert "\n  build:\n" in jobs
    assert "\n  dependency_scan:\n" in jobs
    assert "\n  scan:\n" in jobs
    assert "\n  promote:\n" in jobs
    assert "\n  check-flag:" not in jobs


def test_docker_workflow_promocja_czeka_na_oba_skany():
    workflow = WORKFLOW_PATH.read_text(encoding="utf-8")
    promote = workflow.split("\n  promote:\n", maxsplit=1)[1]

    assert "needs: [build, dependency_scan, scan]" in promote
    assert "needs.dependency_scan.result == 'success'" in promote
    assert "needs.scan.result == 'success'" in promote


def test_release_candidate_wlacza_oba_skany_w_reusable_workflow():
    workflow = RELEASE_CANDIDATE_WORKFLOW_PATH.read_text(encoding="utf-8")

    assert "run_trivy: ${{ !inputs.skip_scan }}" in workflow
    assert "run_dependency_scan: ${{ !inputs.skip_scan }}" in workflow


def _job(sciezka, nazwa):
    return yaml.safe_load(sciezka.read_text(encoding="utf-8"))["jobs"][nazwa]


def test_release_candidate_buduje_rownolegle_ale_nie_publikuje_przed_testami():
    """Build nie czeka na testy, za to `:staging` czeka na testy i skany."""
    build = _job(RELEASE_CANDIDATE_WORKFLOW_PATH, "build")
    assert build["needs"] == "prepare"
    assert build["with"]["publikuj_wywolujacy"] is True

    publish = _job(RELEASE_CANDIDATE_WORKFLOW_PATH, "publish")
    assert set(publish["needs"]) == {"prepare", "tests", "build"}
    assert publish["uses"] == "./.github/workflows/publish-docker-images.yml"
    warunki = [w.strip() for w in publish["if"].split("&&")]
    assert "needs.prepare.result == 'success'" in warunki
    assert "needs.build.result == 'success'" in warunki
    assert (
        "(needs.tests.result == 'success' || needs.tests.result == 'skipped')"
        in warunki
    )


def test_kanoniczne_tagi_tworzy_tylko_workflow_publikacji():
    """Build nie może sam ustawić tagu, gdy publikuje wywołujący."""
    promote = _job(WORKFLOW_PATH, "promote")
    assert "!inputs.publikuj_wywolujacy" in promote["if"]
    assert promote["uses"] == "./.github/workflows/publish-docker-images.yml"

    polecenie = "docker buildx imagetools create \\"
    assert polecenie in PUBLISH_WORKFLOW_PATH.read_text(encoding="utf-8")
    for sciezka in (WORKFLOW_PATH, RELEASE_CANDIDATE_WORKFLOW_PATH):
        assert polecenie not in sciezka.read_text(encoding="utf-8")


def test_refresh_baseline_uzywa_kanonicznego_targetu_make():
    workflow = REFRESH_BASELINE_WORKFLOW_PATH.read_text(encoding="utf-8")

    assert "run: make baseline-update" in workflow
    assert "run: uv run python src/manage.py baseline_rebuild" not in workflow


def test_ci_test_runner_nie_zawiera_node_ani_pelnego_chromium():
    dockerfile = DOCKERFILE_PATH.read_text(encoding="utf-8")
    test_runner = dockerfile.split(" AS test-runner\n", maxsplit=1)[1].split(
        " AS test-runner-local\n", maxsplit=1
    )[0]

    assert "playwright install --only-shell chromium" in dockerfile
    assert "node_modules" not in test_runner
    assert "npm install" not in test_runner
    assert "apt-get install -y nodejs" not in test_runner


def test_ci_test_runner_jest_pushowany_z_kompresja_zstd():
    workflow = TESTS_WORKFLOW_PATH.read_text(encoding="utf-8")

    assert "type=registry,compression=zstd,compression-level=3" in workflow


def test_oficjalny_build_uzywa_kontrolowanego_cache_warstw():
    workflow = WORKFLOW_PATH.read_text(encoding="utf-8")
    dockerfile = DOCKERFILE_PATH.read_text(encoding="utf-8")
    assert "uv.lock docker-bake.hcl /src/" in dockerfile

    bake = BAKE_PATH.read_text(encoding="utf-8")
    base_target = bake.split('target "base" {', maxsplit=1)[1].split(
        'target "appserver" {', maxsplit=1
    )[0]

    assert "no-cache" not in base_target
    assert "BUILD_CACHE_EPOCH = BUILD_CACHE_EPOCH" in base_target
    assert "cache_epoch=$(date -u +%G-%V)" in workflow
    assert "BUILD_CACHE_EPOCH: ${{ steps.source.outputs.cache_epoch }}" in workflow
    assert '--set "base.args.BUILD_CACHE_EPOCH=${BUILD_CACHE_EPOCH}"' in workflow

    base_stage = dockerfile.split(" AS base\n", maxsplit=1)[1].split(
        " AS builder\n", maxsplit=1
    )[0]
    runtime_stage = dockerfile.split(" AS runtime\n", maxsplit=1)[1]
    for stage in (base_stage, runtime_stage):
        assert "ARG BUILD_CACHE_EPOCH=manual" in stage
        assert "Dependency cache epoch: ${BUILD_CACHE_EPOCH}" in stage

    assert runtime_stage.index("ARG BUILD_CACHE_EPOCH=manual") < (
        runtime_stage.index("apt-get update")
    )
    assert runtime_stage.index("apt-get update") < runtime_stage.index(
        "ARG GIT_SHA=unknown"
    )

    builder_stage = dockerfile.split(" AS builder\n", maxsplit=1)[1].split(
        " AS test-venv-builder\n", maxsplit=1
    )[0]
    assert builder_stage.index("\nARG GIT_SHA=unknown\n") < builder_stage.index(
        "\nCOPY . .\n"
    )


def test_ci_cache_test_runnera_jest_per_galaz():
    """Cache test-runnera: tag per galaz, odczyt z jednego zrodla.

    Wspolny tag `:cache` byl nadpisywany przez rownolegle galezie.
    """
    for path in (TESTS_WORKFLOW_PATH, RELEASE_CANDIDATE_WORKFLOW_PATH):
        workflow = path.read_text(encoding="utf-8")
        assert "ref=${{ env.IMAGE_REPO }}:cache,mode=max" not in workflow
        assert '"${IMAGE_REPO}:cache-dev"' in workflow
        # Jedno zrodlo cache-from (kilka naraz gubilo trafienia BuildKita).
        assert (
            "cache-from: type=registry,ref=${{ steps.cache.outputs.from }}\n"
            in workflow
        )


def test_ci_cache_test_runnera_pisze_do_wlasnego_tagu_galezi():
    workflow = TESTS_WORKFLOW_PATH.read_text(encoding="utf-8")

    assert (
        "cache-to: type=registry,ref=${{ steps.cache.outputs.to }},mode=max\n"
        in workflow
    )
    assert "BRANCH: ${{ github.head_ref || github.ref_name }}" in workflow


def test_etapy_testowe_nie_zaleza_od_calego_venv():
    """Assety i przegladarki nie moga dziedziczyc z test-venv-buildera.

    Inaczej kazda zmiana pyproject.toml/uv.lock przebudowuje grunta
    i pobiera Playwrighta od nowa (patrz etap `lock-pins` w Dockerfile).
    """
    dockerfile = DOCKERFILE_PATH.read_text(encoding="utf-8")

    assert "FROM base AS test-assets-builder\n" in dockerfile
    assert "FROM base AS test-browser-builder\n" in dockerfile
    assert "FROM test-venv-builder AS" not in dockerfile
    for plik in ("test-venv.txt", "playwright.txt", "assets.txt"):
        assert f"COPY --from=lock-pins /pins/{plik}" in dockerfile
    # test-runner bierze assety z malego etapu scratch, nie z buildera
    # (patrz komentarz przy etapie test-assets).
    assert "FROM scratch AS test-assets\n" in dockerfile
    assert "COPY --from=test-assets / /src/src/\n" in dockerfile
