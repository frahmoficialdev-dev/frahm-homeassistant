/* Frahm Multiroom: cartão de ambiente. Desenvolvido pela Frahm. Licença MIT. */
const FRAHM_CARD_VERSION = "0.1.0";

const T = {
  pt: {
    title: "Reprodutores de mídia",
    all: "Selecionar tudo",
    cancel: "Cancelar",
    apply: "Aplicar",
    button: "Multiroom",
  },
  en: {
    title: "Media players",
    all: "Select all",
    cancel: "Cancel",
    apply: "Apply",
    button: "Multiroom",
  },
};

function tr(hass, key) {
  const lang = (hass && hass.language) || "pt";
  return (T[lang.slice(0, 2)] || T.pt)[key];
}

function featureCount(config) {
  if (config.features_position === "inline") return 0;
  return (config.features || []).length;
}

class FrahmPlayerCard extends HTMLElement {
  setConfig(config) {
    if (!config || !config.entity || !config.entity.startsWith("media_player.")) {
      throw new Error("frahm-player-card: informe entity (um media_player do Frahm)");
    }
    this._config = config;
    const tile = { ...config, type: "tile" };
    this._tileConfig = tile;
    this._card = undefined;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._card) this._card.hass = hass;
    this._updateButton();
    if (this._dialog) this._renderList();
  }

  getCardSize() {
    return this._card && this._card.getCardSize ? this._card.getCardSize() : 1 + featureCount(this._config);
  }

  getGridOptions() {
    const rows = 1 + featureCount(this._config || {});
    return { columns: 6, rows, min_columns: 6, min_rows: rows };
  }

  static getStubConfig(hass) {
    const e = Object.keys(hass.states).find((k) => k.startsWith("media_player.") && "saida" in hass.states[k].attributes);
    return {
      entity: e || "media_player.frahm",
      features_position: "bottom",
      features: [{ type: "media-player-volume-slider" }, { type: "media-player-source" }],
    };
  }

  async _render() {
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    const root = this.shadowRoot;
    root.innerHTML = `
      <style>
        :host { display: block; height: 100%; }
        .wrap { position: relative; height: 100%; }
        .wrap > .slot, .wrap > .slot > * { height: 100%; }
        button.grp {
          position: absolute; top: 6px; right: 6px; z-index: 1;
          display: flex; align-items: center; gap: 2px;
          border: none; border-radius: 16px; padding: 4px 6px; cursor: pointer;
          background: transparent; color: var(--secondary-text-color);
          --mdc-icon-size: 18px; opacity: .75;
        }
        button.grp:hover { opacity: 1; background: var(--secondary-background-color); }
        button.grp.on { color: var(--primary-color); opacity: 1; }
        button.grp .n { font-size: 11px; font-weight: 600; min-width: 8px; }
      </style>
      <div class="wrap">
        <div class="slot"></div>
        <button class="grp" type="button"><ha-icon icon="mdi:speaker-multiple"></ha-icon><span class="n"></span></button>
      </div>`;
    root.querySelector("button.grp").addEventListener("click", (ev) => {
      ev.stopPropagation();
      this._openDialog();
    });
    const config = this._tileConfig;
    const helpers = await window.loadCardHelpers();
    if (config !== this._tileConfig) return;
    const card = helpers.createCardElement(config);
    if (this._hass) card.hass = this._hass;
    root.querySelector(".slot").appendChild(card);
    this._card = card;
    this._updateButton();
  }

  _members() {
    const st = this._hass && this._config && this._hass.states[this._config.entity];
    return (st && st.attributes.group_members) || [];
  }

  _updateButton() {
    const btn = this.shadowRoot && this.shadowRoot.querySelector("button.grp");
    if (!btn || !this._hass) return;
    const n = this._members().length;
    btn.classList.toggle("on", n > 1);
    btn.querySelector(".n").textContent = n > 1 ? String(n) : "";
    btn.title = tr(this._hass, "button");
  }

  _players() {
    const hass = this._hass;
    const me = this._config.entity;
    const reg = hass.entities || {};
    const device = reg[me] && reg[me].device_id;
    return Object.keys(hass.states)
      .filter((e) => e.startsWith("media_player.") && "saida" in hass.states[e].attributes)
      .filter((e) => !device || (reg[e] && reg[e].device_id === device))
      .sort((a, b) => hass.states[a].attributes.saida - hass.states[b].attributes.saida);
  }

  _names(entityId) {
    const hass = this._hass;
    const st = hass.states[entityId];
    const reg = hass.entities && hass.entities[entityId];
    const dev = reg && reg.device_id && hass.devices && hass.devices[reg.device_id];
    const devName = dev ? dev.name_by_user || dev.name : "";
    let name = (st && st.attributes.friendly_name) || entityId;
    if (devName && name.startsWith(devName + " ")) name = name.slice(devName.length + 1);
    return [name, devName];
  }

  _openDialog() {
    if (this._dialog || !this._hass) return;
    const me = this._config.entity;
    const members = this._members();
    this._selected = new Set(members.length ? members : [me]);
    this._selected.add(me);

    const d = document.createElement("div");
    d.className = "frahm-join";
    d.innerHTML = `
      <style>
        .frahm-join { position: fixed; inset: 0; z-index: 1000; display: flex; align-items: center;
          justify-content: center; background: rgba(0,0,0,.32); font-family: var(--ha-font-family-body, Roboto, sans-serif); }
        .frahm-join .box { background: var(--card-background-color, #fff); color: var(--primary-text-color);
          border-radius: 24px; width: min(460px, calc(100vw - 32px)); max-height: calc(100vh - 64px);
          display: flex; flex-direction: column; box-shadow: 0 8px 32px rgba(0,0,0,.3); }
        .frahm-join header { display: flex; align-items: center; gap: 12px; padding: 18px 20px 14px;
          border-bottom: 1px solid var(--divider-color); }
        .frahm-join header h2 { flex: 1; margin: 0; font-size: 20px; font-weight: 400; }
        .frahm-join .x, .frahm-join .link { background: none; border: none; cursor: pointer; color: inherit; }
        .frahm-join .x { --mdc-icon-size: 22px; padding: 4px; color: var(--primary-text-color); }
        .frahm-join .link { color: var(--primary-color); font-weight: 500; font-size: 14px; }
        .frahm-join ul { list-style: none; margin: 0; padding: 8px 0; overflow: auto; }
        .frahm-join li { display: flex; align-items: center; gap: 16px; padding: 8px 24px; }
        .frahm-join li ha-icon { --mdc-icon-size: 24px; color: var(--state-icon-color, var(--primary-text-color)); }
        .frahm-join li .t { flex: 1; min-width: 0; }
        .frahm-join li .t div:first-child { font-size: 15px; }
        .frahm-join li .t div:last-child { font-size: 13px; color: var(--secondary-text-color); }
        .frahm-join footer { display: flex; justify-content: flex-end; gap: 8px; padding: 12px 20px 18px; }
        .frahm-join footer button { border: none; border-radius: 20px; padding: 10px 18px; font-size: 14px;
          font-weight: 500; cursor: pointer; background: none; color: var(--primary-color); }
        .frahm-join footer button.ok { background: var(--primary-color); color: var(--text-primary-color, #fff); }
        .frahm-join footer button:disabled { opacity: .5; cursor: default; }
        .frahm-join input[type=checkbox] { width: 20px; height: 20px; accent-color: var(--primary-color); }
      </style>
      <div class="box" role="dialog" aria-modal="true">
        <header>
          <button class="x" type="button" aria-label="${tr(this._hass, "cancel")}"><ha-icon icon="mdi:close"></ha-icon></button>
          <h2>${tr(this._hass, "title")}</h2>
          <button class="link all" type="button">${tr(this._hass, "all")}</button>
        </header>
        <ul></ul>
        <footer>
          <button class="cancel" type="button">${tr(this._hass, "cancel")}</button>
          <button class="ok" type="button">${tr(this._hass, "apply")}</button>
        </footer>
      </div>`;
    const close = () => this._closeDialog();
    d.addEventListener("click", (ev) => { if (ev.target === d) close(); });
    d.querySelector(".x").addEventListener("click", close);
    d.querySelector(".cancel").addEventListener("click", close);
    d.querySelector(".all").addEventListener("click", () => {
      this._players().forEach((e) => this._selected.add(e));
      this._renderList();
    });
    d.querySelector(".ok").addEventListener("click", () => this._apply());
    this._onKey = (ev) => { if (ev.key === "Escape") close(); };
    document.addEventListener("keydown", this._onKey);
    document.body.appendChild(d);
    this._dialog = d;
    this._renderList();
  }

  _renderList() {
    const ul = this._dialog.querySelector("ul");
    const me = this._config.entity;
    ul.innerHTML = "";
    for (const e of this._players()) {
      const [name, dev] = this._names(e);
      const li = document.createElement("li");
      li.innerHTML = `<ha-icon icon="mdi:speaker"></ha-icon><div class="t"><div></div><div></div></div>`;
      li.querySelector(".t div:first-child").textContent = name;
      li.querySelector(".t div:last-child").textContent = dev;
      let sw;
      if (customElements.get("ha-switch")) {
        sw = document.createElement("ha-switch");
      } else {
        sw = document.createElement("input");
        sw.type = "checkbox";
      }
      sw.checked = this._selected.has(e);
      sw.disabled = e === me;
      sw.addEventListener("change", () => {
        if (sw.checked) this._selected.add(e);
        else this._selected.delete(e);
      });
      li.appendChild(sw);
      ul.appendChild(li);
    }
  }

  async _apply() {
    const hass = this._hass;
    const me = this._config.entity;
    const before = new Set(this._members());
    const add = [...this._selected].filter((e) => e !== me && !before.has(e));
    const remove = [...before].filter((e) => e !== me && !this._selected.has(e));
    const ok = this._dialog.querySelector(".ok");
    ok.disabled = true;
    try {
      if (add.length) await hass.callService("media_player", "join", { group_members: add }, { entity_id: me });
      for (const e of remove) await hass.callService("media_player", "unjoin", {}, { entity_id: e });
      this._closeDialog();
    } catch (err) {
      ok.disabled = false;
      alert(err && err.message ? err.message : String(err));
    }
  }

  _closeDialog() {
    if (this._dialog) this._dialog.remove();
    this._dialog = undefined;
    document.removeEventListener("keydown", this._onKey);
  }

  disconnectedCallback() {
    this._closeDialog();
  }
}

function defineFrahmCard() {
  const registry = window.customElements;
  if (registry.get("frahm-player-card")) return;
  registry.define("frahm-player-card", FrahmPlayerCard);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === "frahm-player-card")) {
    window.customCards.push({
      type: "frahm-player-card",
      name: "Frahm: ambiente",
      description: "Ambiente do multiroom Frahm com o botão de juntar ambientes (multiroom).",
      preview: false,
    });
  }
  console.info(`%c FRAHM-PLAYER-CARD %c ${FRAHM_CARD_VERSION} `, "background:#03a9f4;color:#fff", "");
}

(async () => {
  for (let i = 0; i < 1200 && !window.customElements.get("home-assistant"); i++) {
    await new Promise((r) => setTimeout(r, 50));
  }
  defineFrahmCard();
})();
