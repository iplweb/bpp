// @vitest-environment jsdom
//
// djangoql-completion-opis-pol.js: po nadejściu opisu pól lista podpowiedzi ma
// się odświeżyć, ale nie otworzyć sama. Sprawdzamy na atrapie widżetu.
import { afterEach, beforeAll, beforeEach, describe, expect, test, vi } from "vitest";

const OPIS = { current_model: "bpp.rekord", models: {} };

let api;
let Atrapa;
let pokazano;

beforeAll(async () => {
    await import("../../src/bpp/static/bpp/js/djangoql-completion-opis-pol.js");
    api = window.bppDjangoQLOpisPol;
});

beforeEach(() => {
    vi.useFakeTimers();
    document.body.innerHTML = "<textarea></textarea><input>";
    // Jak w widżecie: opis pól wczytywany PRZED ustawieniem pola i listy.
    Atrapa = function (options) {
        this.options = options;
        this.currentModel = null;
        this.loadIntrospections(options.introspections);
        this.textarea = document.querySelector("textarea");
        this.completion = document.createElement("div");
        this.completionEnabled = true;
    };
    // Bez opisu pól widżet nie ma podpowiedzi, więc chowa listę.
    pokazano = vi.fn();
    Atrapa.prototype.popupCompletion = function () {
        if (this.currentModel) pokazano();
        else this.hideCompletion();
    };
    Atrapa.prototype.hideCompletion = function () {
        this.completion.style.display = "none";
    };
    Atrapa.prototype.getJson = function (url, opcje) {
        this.odpowiedz = opcje.success;
    };
    Atrapa.prototype.loadIntrospections = function (opis) {
        this.currentModel = opis.current_model;
    };
    api.install(Atrapa);
});

afterEach(() => vi.useRealTimers());

function utworz(introspections, { fokus = true, otwarta = false } = {}) {
    const widzet = new Atrapa({ introspections });
    if (fokus) widzet.textarea.focus();
    if (otwarta) widzet.completion.style.display = "block";
    return widzet;
}

describe("opis pól spod adresu", () => {
    test("odświeża otwartą listę", () => {
        const widzet = utworz("introspect/", { otwarta: true });
        widzet.odpowiedz(OPIS);
        vi.runAllTimers();
        expect(widzet.currentModel).toBe("bpp.rekord");
        expect(pokazano).toHaveBeenCalledTimes(1);
    });

    test("pokazuje listę temu, kto pisał przed nadejściem opisu", () => {
        const widzet = utworz("introspect/");
        widzet.popupCompletion(); // klawisz
        widzet.odpowiedz(OPIS);
        vi.runAllTimers();
        expect(pokazano).toHaveBeenCalledTimes(1);
    });

    test("Escape lub wyjście z pola odwołuje czekanie", () => {
        const widzet = utworz("introspect/");
        widzet.popupCompletion();
        widzet.hideCompletion();
        widzet.odpowiedz(OPIS);
        vi.runAllTimers();
        expect(pokazano).not.toHaveBeenCalled();
    });

    test("sam fokus nie otwiera listy", () => {
        const widzet = utworz("introspect/");
        widzet.odpowiedz(OPIS);
        vi.runAllTimers();
        expect(pokazano).not.toHaveBeenCalled();
    });

    test("nie rusza listy, gdy fokus jest gdzie indziej", () => {
        const widzet = utworz("introspect/", { fokus: false, otwarta: true });
        document.querySelector("input").focus();
        widzet.odpowiedz(OPIS);
        vi.runAllTimers();
        expect(pokazano).not.toHaveBeenCalled();
    });

    test("nie rusza wyłączonych podpowiedzi", () => {
        const widzet = utworz("introspect/", { otwarta: true });
        widzet.completionEnabled = false;
        widzet.odpowiedz(OPIS);
        vi.runAllTimers();
        expect(pokazano).not.toHaveBeenCalled();
    });
});

describe("widżet tworzony z gotowym opisem pól", () => {
    test("podpowiada do tekstu wpisanego przed jego utworzeniem", () => {
        document.querySelector("textarea").value = "rok";
        const widzet = utworz(OPIS);
        vi.runAllTimers();
        expect(pokazano).toHaveBeenCalledTimes(1);
    });

    test("nie otwiera listy, gdy nikt nic nie wpisał", () => {
        const widzet = utworz(OPIS);
        vi.runAllTimers();
        expect(pokazano).not.toHaveBeenCalled();
    });
});

test("install nie podmienia drugi raz; brak widżetu nie jest błędem", () => {
    expect(api.install(Atrapa)).toBe(false);
    expect(api.install(undefined)).toBe(false);
});
