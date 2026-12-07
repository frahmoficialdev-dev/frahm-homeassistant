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

- Home Assistant 2025.2 ou mais novo, com o [HACS](https://hacs.xyz).
- Multiroom Frahm na mesma rede do Home Assistant.

## Instalação

1. No Home Assistant abra **HACS → ⋮ → Repositórios personalizados**.
2. Cole `https://github.com/frahmoficialdev-dev/frahm-homeassistant`, categoria **Integração**,
   e clique em **Adicionar**.
3. Procure **Frahm Multiroom**, clique em **Baixar** e reinicie o Home Assistant.

## Configuração

1. Abra **Configurações → Dispositivos e serviços**.
2. O multiroom aparece em "Descobertos": clique em **Configurar**. Se não aparecer, use
   **Adicionar integração → Frahm Multiroom** e escolha o produto ou digite o IP.
3. Se o produto tiver senha, digite a mesma do app Frahm.

## Cartão do painel

A integração traz o cartão **Frahm: ambiente**, com o botão para juntar ambientes:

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
