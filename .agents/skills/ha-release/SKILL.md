---
name: ha-release
description: >-
  Explica e recupera a publicação automática de releases GitHub/HACS/Marketplace
  da integração slce_videolock. Use ao investigar falhas ou o fluxo de release.
---

# Release SL-CE Videolock (HACS / Marketplace)

## Publicação automática

O workflow `.github/workflows/release.yaml` executa em todo push para `main`:

`validar → bump patch → README/CHANGELOG → ZIP → commit → tag + GitHub Release`

- A versão é SemVer estável, sem `v`, igual à do `manifest.json`.
- HACS recebe `dist/slce_videolock.zip` como asset da GitHub Release.
- `README.md` é o texto exibido pelo Marketplace/HA (`render_readme: true`) e recebe somente a versão atual e o link para `CHANGELOG.md`.
- `CHANGELOG.md` recebe uma entrada `## [versão] - AAAA-MM-DD` em cada release; a data vem do commit de origem e o resumo usa mensagens de commits relevantes, nunca a mensagem boilerplate de merge.
- O resumo exclui commits de merge e commits automáticos de release. Se não houver mensagem de alteração útil, a preparação falha explicitamente; não é gerada uma nota genérica.
- A preparação é idempotente por `Release-Source`; o changelog também rejeita duplicatas conflitantes e não repete uma entrada igual.
- O workflow usa somente o `GITHUB_TOKEN`; requer `contents: write` nas permissões do Actions.
- Se proteção de branch/ruleset bloquear push direto, permita que a GitHub Actions app atualize `main`.
- O commit automático usa `[skip ci]` e o workflow ignora eventos de `github-actions[bot]`, evitando loops.

## Recuperação

Se uma execução falhar:

1. Verifique qual job falhou em **Actions → Release**.
2. Se `contents: write` falhar, habilite **Settings → Actions → General → Workflow permissions → Read and write permissions**.
3. Se o push for recusado por proteção/ruleset, permita o GitHub Actions app atualizar `main`.
4. Corrija a causa e reexecute o mesmo run; o trailer `Release-Source` torna a preparação idempotente para aquele push.
5. Se o commit de versão já está em `main`, confirme que a tag da mesma versão e o asset `slce_videolock.zip` foram publicados antes de tentar qualquer reparo manual.

Checks locais equivalentes:

```bash
python scripts/check_manifest.py
python -m unittest discover -s tests -v
python scripts/build_release_zip.py
```

O ZIP deve conter `manifest.json` na raiz (não em `slce_videolock/`). O `hacs.json` precisa manter `zip_release: true` e `filename: "slce_videolock.zip"`.
