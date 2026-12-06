---
name: slce-videolock-dev
description: >-
  Desenvolve a integração Home Assistant slce_videolock (unlock + câmera +
  sensores da Fechadura SL-CE). Use ao implementar, depurar ou estender o
  custom_component; sempre cruzar com xtend_tuya, tuya-smart-lock e
  ha-tuya-lock-monitor.
---

# SL-CE Videolock — desenvolvimento

## Antes de mudar código

1. Ler `AGENTS.md` e `docs/device-sl-ce.md`
2. Ler `docs/references.md` e abrir os 3 repos referência
3. Manter **um device** no `device_registry` por fechadura

## Repos referência (clone se necessário)

```bash
# opcional, pasta /tmp ou sibling
git clone --depth 1 https://github.com/nicolasglg/tuya-smart-lock.git
git clone --depth 1 https://github.com/azerty9971/xtend_tuya.git
git clone --depth 1 https://github.com/crestall/ha-tuya-lock-monitor.git
```

Mapear:

| Feature | Onde olhar primeiro |
|---------|---------------------|
| Ticket unlock | `tuya-smart-lock` → API lock / ticket |
| Camera entity | `xtend_tuya` → camera platform / videolock |
| Battery, doorbell, last_* | `ha-tuya-lock-monitor` → sensors |

## Estrutura alvo

```
custom_components/slce_videolock/
  __init__.py
  manifest.json
  const.py
  config_flow.py          # credenciais → device → PIN → poll interval (+ options)
  pin.py                  # PBKDF2 hash/verify do unlock PIN
  tuya_api.py             # ticket unlock + status (MIT refs)
  coordinator.py          # cloud poll (intervalo configurável, default 60s)
  entity.py               # DeviceInfo (DOMAIN, device_id)
  lock.py                 # ticket unlock/lock + code_format (PIN)
  camera.py               # stub — ver docs/camera-todo.md (GPL xtend)
  sensor.py
  binary_sensor.py
  strings.json
  translations/en.json
```

Unlock real = Cloud ticket (`TICKET_ENDPOINT` → `DOOR_OPERATE_ENDPOINT`), nunca LAN.
PIN remoto = definido só no config flow; `lock.code_format = ^\d{4}$`; validar hash em `async_unlock`.
Poll = `options.update_interval` (1–600s, default 60); OptionsFlow permite mudar sem reinstall.
Fotos opcionais de câmera secundária: OptionsFlow aceita uma entidade `camera` (vazio/desativado por padrão) e atraso de 0–300s; grava em `config/slce_videolock/<device_id>/secondary_camera/` e compartilha a retenção das fotos. Disparar por acesso confirmado em registros Tuya ou transição observada para destravado (`lock_motor_state`), nunca só pelo serviço local `unlock`; deduplicar atualizações de estado/registro do mesmo acesso e manter captura independente do método (face, remoto etc.).
Câmera: não copiar código GPL do xtend_tuya; implementar allocate OpenAPI depois.

## Device ID de teste (RuGiu)

`eba0b0f3d9b38977ed8b0a` — não commitar Access Secret.

## Câmera (Cloud allocate)

- Endpoint: `POST /v1.0/devices/{id}/stream/actions/allocate` body `{"type":"hls"|"rtsp"}`
- Código: `tuya_api.async_allocate_stream*` + `camera.stream_source`
- Detalhes / teste HAOS: `docs/camera-todo.md`
- **Não** copiar GPL de xtend_tuya

## Checklist PR

- [x] Unlock path documentado (cloud ticket)
- [x] Entidades no mesmo device (incl. câmera)
- [ ] Sem secrets no git
- [ ] Validar manifest e testes antes do merge
- [ ] Após merge em `main`, confirmar a GitHub Release automática e a versão/README atualizados
