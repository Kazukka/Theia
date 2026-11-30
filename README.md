# Theia 

Theia is an AI visual companion that helps blind and visually impaired people understand their surroundings through real-time computer vision and a friendly voice. This repository is the informational website that explains the idea, shows how the device will work, and includes a simulated concept demo.

## Project status

Theia is in early development. Camera capture (Phase 1) works. Object detection, facial expressions, speech and conversation are planned. The demo on this site is a simulation, not the live product.

## Repository layout

- Repository root: the website (this README, `src/`, `package.json`). It is synced with Lovable.
- `device/`: the Python device app (camera, object detection, and later voice). See [device/README.md](device/README.md).

## What's on the site

- **Hero** — introduction to Theia and a current-status band
- **The idea** — what a white cane can and can't tell you
- **Meet Theia** — the companion experience being worked towards
- **How it works** — the planned camera → vision → voice pipeline
- **Everyday moments** — imagined example situations
- **Principles** — supports the cane, never identifies people, honest about uncertainty
- **The journey** — development phases and what's done
- **Concept demo** — a scripted, simulated room scene with captions and optional voice

## Tech stack

- TanStack Start (React 19, TanStack Router) with Vite 7
- TypeScript
- Tailwind CSS v4
- Radix UI primitives and lucide-react icons
- TanStack Query
- Vitest and Testing Library for tests

## Run locally

This project uses [Bun](https://bun.sh).

```sh
git clone https://github.com/Kazukka/Theia.git
cd Theia
bun install
bun run dev
```

Run the tests with `bun run test`.

## Related

The main Theia device software is a separate Python project (OpenCV for camera capture, YOLO object detection planned).

## Built with Lovable

This website was built with [Lovable](https://lovable.dev).

Third-year engineering mini project by Ankit.
