# Swanix Autopilot

A small collection of automation scripts that run on GitHub Actions.

## 🆕 New: Swanix Motion Studios

All the Motion tools are now one master tool. Type a prompt, pick a tool or leave it on **auto**, and the finished film lands in Telegram.

- **7 tools in one workflow**: Studio (7 engines), Cinema, FX, Human, Human Director, Human Spec, Human Inspect
- **Auto routing**: explainers, skits, VFX and realistic-human stories each go to the right tool
- **Telegram delivery** for every final file, from any tool
- [▶ Run it](https://github.com/Arindam5294/swanix-autopilot/actions/workflows/swanix-motion-studios.yml) · [Read the guide](motionstudio/README.md)

## What's inside

- **shield/**: scheduled audit and status page publishing
- **jobs/**: scheduled job-listing alerts
- **motionstudio/**: Swanix Motion Studios, the master video tool (prompt → film → Telegram)
- **botbeat/**: short-form video generation
- **alpha/**: news digest bot (off by default)
- **common/**: shared helpers

## How it works

Each folder has a workflow in `.github/workflows/` that runs on a schedule or on demand. Configuration and API keys are stored as GitHub Actions secrets and are never committed to the repository.

## License

Personal project. Feel free to look around.
