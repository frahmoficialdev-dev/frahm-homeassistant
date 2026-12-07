# Frahm Multiroom para Home Assistant

<img src="custom_components/frahm_multiroom/brand/logo.png" alt="Frahm" width="360">

Integração oficial da **Frahm** para controlar os multirooms **MR4 e MR6** pelo Home Assistant,
pela rede local, sem nuvem.

## Recursos

- Cada ambiente aparece como um player: liga/desliga, volume, mudo e entrada.
- Grave, agudo, relé e volume por lado (quando a saída não está em estéreo).
- Multiroom: junte ambientes para tocarem juntos.
- Streaming: música, capa e controles quando o ambiente está numa entrada de streaming.
- Geração 2: modo ECO e sensor de áudio, útil para automações.
- O produto é encontrado sozinho na rede.

## Requisitos

- Home Assistant 2025.2 ou mais novo.
- Conta no GitHub (gratuita), pedida pelo Home Assistant ao adicionar o repositório.
- Multiroom Frahm na mesma rede do Home Assistant.

## Instalação

### Home Assistant 2026.11 ou mais novo (Marketplace)

1. Abra **Configurações → Marketplace** (na primeira vez, aceite o aviso).
2. No canto superior direito, toque em **Adicionar do link**, cole
   `https://github.com/frahmoficialdev-dev/frahm-homeassistant` e toque em **Adicionar**.
3. Abra **Frahm Multiroom**, toque em **Instalar** e reinicie se o Home Assistant pedir.

### Versões anteriores (HACS)

1. Instale o [HACS](https://hacs.xyz/docs/use/), se ainda não tiver.
2. Abra **HACS → ⋮ → Repositórios personalizados**, cole o endereço acima, categoria
   **Integração**, e clique em **Adicionar**.
3. Procure **Frahm Multiroom**, clique em **Baixar** e reinicie o Home Assistant.

## Configuração

1. Abra **Configurações → Dispositivos e serviços**.
2. O multiroom aparece em "Descobertos": clique em **Configurar**. Se não aparecer, use
   **Adicionar integração → Frahm Multiroom** e escolha o produto ou digite o IP.
3. Se o produto tiver senha, digite a mesma do app Frahm.

## Painel de som

<img src="images/painel-som.png" alt="Painel de som" width="800">

1. Abra **Configurações → Painéis (Dashboards) → Adicionar painel → Novo painel do zero**, dê o nome **Som** e
   marque **Mostrar no menu lateral**.
2. Abra o painel **Som**, toque no lápis e depois em **⋮ → Editor de configuração bruta**.
3. Apague o conteúdo, cole o código abaixo e toque em **Salvar**.
4. Se o navegador mostrar "Custom element doesn't exist", recarregue a página (Ctrl+F5).

O código usa os nomes de fábrica do MR6_2S (Ambiente A a F). Em outro modelo, troque `frahm_mr6_2s`
pelo início dos nomes das suas entidades; no MR4, apague também as seções E e F.
Se os ambientes já tinham outros nomes na instalação, troque os nomes das entidades (veja em
**Configurações → Entidades**, buscando "frahm").

<details>
<summary>Código do painel</summary>

```yaml
title: Som
views:
  - title: Ambientes
    path: ambientes
    icon: mdi:speaker-multiple
    type: sections
    max_columns: 3
    dense_section_placement: true
    sections:
      - type: grid
        cards:
          - type: heading
            heading: Ambiente A
            heading_style: title
          - type: custom:frahm-player-card
            entity: media_player.frahm_mr6_2s_ambiente_a
            show_entity_picture: true
            state_content:
              - state
              - multiroom
              - media_title
              - media_artist
            features_position: bottom
            features:
              - type: media-player-playback
              - type: media-player-volume-slider
              - type: media-player-source
            grid_options:
              columns: 12
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_a_grave
            name: Grave
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_a_agudo
            name: Agudo
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: switch.frahm_mr6_2s_rele_a
            name: Relé
            grid_options:
              columns: 12
      - type: grid
        cards:
          - type: heading
            heading: Ambiente B
            heading_style: title
          - type: custom:frahm-player-card
            entity: media_player.frahm_mr6_2s_ambiente_b
            show_entity_picture: true
            state_content:
              - state
              - multiroom
              - media_title
              - media_artist
            features_position: bottom
            features:
              - type: media-player-playback
              - type: media-player-volume-slider
              - type: media-player-source
            grid_options:
              columns: 12
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_b_grave
            name: Grave
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_b_agudo
            name: Agudo
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_lb
            name: Volume L
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
            visibility:
              - condition: state
                entity: number.frahm_mr6_2s_ambiente_lb
                state_not: unavailable
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_rb
            name: Volume R
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
            visibility:
              - condition: state
                entity: number.frahm_mr6_2s_ambiente_rb
                state_not: unavailable
          - type: tile
            entity: switch.frahm_mr6_2s_rele_b
            name: Relé
            grid_options:
              columns: 12
      - type: grid
        cards:
          - type: heading
            heading: Ambiente C
            heading_style: title
          - type: custom:frahm-player-card
            entity: media_player.frahm_mr6_2s_ambiente_c
            show_entity_picture: true
            state_content:
              - state
              - multiroom
              - media_title
              - media_artist
            features_position: bottom
            features:
              - type: media-player-playback
              - type: media-player-volume-slider
              - type: media-player-source
            grid_options:
              columns: 12
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_c_grave
            name: Grave
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_c_agudo
            name: Agudo
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: switch.frahm_mr6_2s_rele_c
            name: Relé
            grid_options:
              columns: 12
      - type: grid
        cards:
          - type: heading
            heading: Ambiente D
            heading_style: title
          - type: custom:frahm-player-card
            entity: media_player.frahm_mr6_2s_ambiente_d
            show_entity_picture: true
            state_content:
              - state
              - multiroom
              - media_title
              - media_artist
            features_position: bottom
            features:
              - type: media-player-playback
              - type: media-player-volume-slider
              - type: media-player-source
            grid_options:
              columns: 12
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_d_grave
            name: Grave
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_d_agudo
            name: Agudo
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_ld
            name: Volume L
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
            visibility:
              - condition: state
                entity: number.frahm_mr6_2s_ambiente_ld
                state_not: unavailable
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_rd
            name: Volume R
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
            visibility:
              - condition: state
                entity: number.frahm_mr6_2s_ambiente_rd
                state_not: unavailable
          - type: tile
            entity: switch.frahm_mr6_2s_rele_d
            name: Relé
            grid_options:
              columns: 12
      - type: grid
        cards:
          - type: heading
            heading: Ambiente E
            heading_style: title
          - type: custom:frahm-player-card
            entity: media_player.frahm_mr6_2s_ambiente_e
            show_entity_picture: true
            state_content:
              - state
              - multiroom
              - media_title
              - media_artist
            features_position: bottom
            features:
              - type: media-player-playback
              - type: media-player-volume-slider
              - type: media-player-source
            grid_options:
              columns: 12
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_e_grave
            name: Grave
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_e_agudo
            name: Agudo
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: switch.frahm_mr6_2s_rele_e
            name: Relé
            grid_options:
              columns: 12
      - type: grid
        cards:
          - type: heading
            heading: Ambiente F
            heading_style: title
          - type: custom:frahm-player-card
            entity: media_player.frahm_mr6_2s_ambiente_f
            show_entity_picture: true
            state_content:
              - state
              - multiroom
              - media_title
              - media_artist
            features_position: bottom
            features:
              - type: media-player-playback
              - type: media-player-volume-slider
              - type: media-player-source
            grid_options:
              columns: 12
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_f_grave
            name: Grave
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_f_agudo
            name: Agudo
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_lf
            name: Volume L
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
            visibility:
              - condition: state
                entity: number.frahm_mr6_2s_ambiente_lf
                state_not: unavailable
          - type: tile
            entity: number.frahm_mr6_2s_ambiente_rf
            name: Volume R
            features_position: bottom
            features:
              - type: numeric-input
                style: slider
            grid_options:
              columns: 6
            visibility:
              - condition: state
                entity: number.frahm_mr6_2s_ambiente_rf
                state_not: unavailable
          - type: tile
            entity: switch.frahm_mr6_2s_rele_f
            name: Relé
            grid_options:
              columns: 12
      - type: grid
        cards:
          - type: heading
            heading: Produto
            heading_style: title
          - type: tile
            entity: switch.frahm_mr6_2s_eco
            name: Modo ECO
            grid_options:
              columns: 12
```

</details>

Para um ambiente só, use o cartão **Frahm: ambiente**:

```yaml
type: custom:frahm-player-card
entity: media_player.frahm_mr6_2s_ambiente_a
features_position: bottom
features:
  - type: media-player-playback
  - type: media-player-volume-slider
  - type: media-player-source
```

## Suporte

Dúvidas e problemas: abra uma [issue](https://github.com/frahmoficialdev-dev/frahm-homeassistant/issues).

## Licença

Desenvolvida pela Frahm. Licença MIT (veja `LICENSE`).
