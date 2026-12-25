---
title: "Complete Guide to Setting Up a Tauri Project with M1 Mac"
description: "A step-by-step guide to setting up a Tauri v2 desktop app with a Vite frontend on an Apple Silicon (M1) Mac."
date: 2024-11-12 00:00:00 +0900
categories: [Development, Tauri]
tags: [tauri, react, vue, rust, m1-mac, desktop-app]
author: seoultech
image:
  path: assets/img/posts/tauri-setup/my_tauri_app.png
  alt: Tauri Application Setup
---

## Introduction

This guide sets up a Tauri v2 desktop app with a Vite frontend on an Apple Silicon (M1) Mac. It gives two paths: the `create-tauri-app` scaffolder, or adding Tauri by hand to an existing Vite app. Either way, `npm run tauri dev` starts the app and `npm run tauri build` builds it.

> **Update (2026-12).** The manual path did not work as written: without a `tauri` script, `npm run tauri dev` fails; some of the values that `tauri init` suggests do not match this guide; and `tauri build` rejects the identifier that it writes. The binary of that path is also called `app`, not `my-tauri-app`. The sample versions now show a Vite 8 scaffold.
{: .prompt-info }

## Prerequisites (One-time Setup)

Install a current **Node.js LTS** (long-term support) release with npm before starting the JavaScript/Vite steps (for example via the [Node.js download page](https://nodejs.org/en/download) or a version manager). The representative Vite 8 scaffold below requires Node 20.19+ or 22.12+; verify the version selected by the current scaffolder rather than assuming macOS includes Node.

```bash
node --version
npm --version
```

### 1. Development Environment Setup
```bash
# 1. Install Xcode Command Line Tools
xcode-select --install

# 2. Install Rust
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh

# 3. Apply environment variables
source $HOME/.cargo/env

# 4. (Optional) Only for cross builds, for example from an Intel Mac.
#    A native rustup install on Apple Silicon already includes this target.
rustup target add aarch64-apple-darwin
```

## Project Setup (Recommended: Quick Path)

Tauri's official scaffolder is `create-tauri-app`. It sets up the frontend, the `src-tauri/` directory, and their configuration in one step.

```bash
# Navigate to your preferred location (e.g., Desktop/CSE)
cd ~/Desktop/CSE

# Scaffold a new Tauri app. At the prompts, enter the project name my-tauri-app
# (the default is tauri-app) and pick a frontend like React or Vue.
npm create tauri-app@latest

# Move into the created project and install dependencies
cd my-tauri-app
npm install
```

When prompted, choose React or Vue as the UI template and JavaScript as the UI flavor. This produces the project structure shown below, including `src-tauri/`. The listing leaves out a few generated files, such as `.gitignore`.

## Project Setup (Manual: Add Tauri to an Existing Vite App)

If you already have a Vite frontend (or want to wire things up by hand), follow this path instead. The key step is `npx tauri init`, which is what actually creates the `src-tauri/` directory.

### 1. Create Project Directory
```bash
# Navigate to your preferred location (e.g., Desktop/CSE)
cd ~/Desktop/CSE

# Create an empty directory for Vite
mkdir my-tauri-app
cd my-tauri-app
```

### 2. Frontend Setup
```bash
# For React
npm create --yes vite@latest . -- --template react --no-interactive
# For Vue, run this instead:
# npm create --yes vite@latest . -- --template vue --no-interactive

# Install dependencies
npm install
```

Run Vite's scaffolder before adding other files. With `--no-interactive`, it cancels in a folder that already has files instead of overwriting an earlier `package.json`. Without that flag, it asks questions, and the last one installs the packages and starts a dev server by default.

### 3. Install Tauri
```bash
# Runtime API used by the frontend
npm install @tauri-apps/api@^2

# Project-local CLI used by npm scripts
npm install --save-dev @tauri-apps/cli@^2

# Add the `tauri` script that `npm run tauri ...` calls
npm pkg set scripts.tauri=tauri
```

### 4. Add Tauri (creates src-tauri/)
```bash
# This generates the src-tauri/ directory and its configuration.
# The flags set the values that this guide uses. Without them, the prompts suggest
# others (React: ../build and port 3000; Vue: port 8080).
# Press Enter at the two remaining prompts, app name and window title.
npx tauri init --frontend-dist ../dist --dev-url http://localhost:1420/ \
  --before-dev-command "npm run dev" --before-build-command "npm run build"
```

`tauri init` writes `"identifier": "com.tauri.dev"` into `src-tauri/tauri.conf.json`. Change it to your own reverse-domain name (only letters, digits, hyphens and periods), such as `com.yourname.mytauriapp`, because [`tauri build` rejects the default](https://v2.tauri.app/reference/config/#identifier). Do not end the name in `.app`; the CLI [warns about that](https://github.com/tauri-apps/tauri/blob/tauri-cli-v2.13.1/crates/tauri-cli/src/build.rs#L190-L195) because it conflicts with the macOS bundle extension.

Plain Vite defaults to port 5173, whereas the current `create-tauri-app` Vite templates use 1420. Either port works, but `vite.config.js` and `build.devUrl` must agree. For the manual React path in this guide, use a fixed server configuration while retaining the generated framework plugin (Vue users should retain `@vitejs/plugin-vue` instead):

```javascript
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: {
    port: 1420,
    strictPort: true
  }
})
```

## Project Structure
Your project should look like this:
```text
my-tauri-app/
├── src/                       # React/Vue frontend source
├── src-tauri/
│   ├── capabilities/
│   │   └── default.json
│   ├── icons/
│   ├── src/
│   │   ├── lib.rs
│   │   └── main.rs
│   ├── build.rs
│   ├── Cargo.toml
│   └── tauri.conf.json
├── index.html
├── package.json
├── package-lock.json
└── vite.config.js
```

`node_modules/`, `dist/`, and `src-tauri/target/` are generated directories and should normally be ignored rather than presented as source files.

## Configuration Files

### 1. package.json
```json
{
  "name": "my-tauri-app",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview",
    "tauri": "tauri"
  },
  "dependencies": {
    "react": "^19.1.0",
    "react-dom": "^19.1.0",
    "@tauri-apps/api": "^2",
    "@tauri-apps/plugin-opener": "^2"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "^6.0.2",
    "vite": "^8.0.16",
    "@tauri-apps/cli": "^2"
  }
}
```

This is the `package.json` that `create-tauri-app` 4.7.5 wrote for its React template on 2026-12-23. Keep the mutually compatible versions produced by one scaffolder run and commit `package-lock.json`.

### 2. src-tauri/tauri.conf.json
```json
{
  "$schema": "https://schema.tauri.app/config/2",
  "identifier": "com.myapp.dev",
  "productName": "my-tauri-app",
  "version": "0.1.0",
  "build": {
    "beforeDevCommand": "npm run dev",
    "beforeBuildCommand": "npm run build",
    "devUrl": "http://localhost:1420/",
    "frontendDist": "../dist"
  },
  "app": {
    "security": {
      "csp": null
    },
    "windows": [
      {
        "fullscreen": false,
        "height": 600,
        "resizable": true,
        "title": "My Tauri App",
        "width": 800
      }
    ]
  },
  "bundle": {
    "active": true,
    "targets": "all",
    "icon": [
      "icons/32x32.png",
      "icons/128x128.png",
      "icons/128x128@2x.png",
      "icons/icon.icns",
      "icons/icon.ico"
    ]
  }
}
```

## Running the Project

### 1. Development Mode
You only need a single command:

```bash
# Start the Tauri application
npm run tauri dev
```

Because `tauri.conf.json` sets `"beforeDevCommand": "npm run dev"`, running `npm run tauri dev` automatically starts the frontend dev server for you—there is no need to open a second terminal.

Check the terminal output for any errors, and see the problems below if needed.

## Important Notes

1. **Directory Navigation**
   - Run npm commands from the project root (my-tauri-app)
   - Cargo commands should be run from src-tauri directory

2. **File Locations**
   - Frontend code goes in src/
   - Rust backend code goes in src-tauri/src/
   - Tauri's own configuration files stay in src-tauri/

3. **Development Workflow**
   - `npm run tauri dev` auto-starts the frontend dev server via beforeDevCommand
   - Frontend changes use Vite's hot module replacement (HMR)
   - Tauri CLI watches Rust-side changes and recompiles/restarts the native process; this is not state-preserving hot module replacement

4. **M1 Mac Specific**
   - A native rustup install on Apple Silicon already includes the `aarch64-apple-darwin` target; add it only to cross-compile from another host, such as an Intel Mac
   - Run `rustup update stable` and use the Rust version required by the exact Tauri dependencies in `Cargo.lock`; the minimum can rise across Tauri 2.x releases

## Building for Production
```bash
# From project root
npm run tauri build
```
The native executable is written under `src-tauri/target/release/`. Packaged macOS artifacts are normally under `src-tauri/target/release/bundle/macos/` (`.app`) and `src-tauri/target/release/bundle/dmg/` (`.dmg`). With an explicit `--target`, all of these go under `src-tauri/target/<triple>/release/` instead. The build command bundles the configured formats by default.

## Problem 1: `cargo` Is Not Found

### Symptom

A "cargo not found" error.

### Root Cause

The Rust installer puts `cargo` into `~/.cargo/bin`. It tries to add that directory to `PATH`, but [the change may not reach the open terminal, or may not succeed at all](https://www.rust-lang.org/tools/install).

### Solution

```bash
# Reinstall Rust
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
source $HOME/.cargo/env
```

**Lesson:** After installing Rust, check that the shell that runs the build has `~/.cargo/bin` on its `PATH`.

## Problem 2: The Frontend Dev Server Does Not Start

### Symptom

Check if you see this message:
```text
Warn Waiting for your frontend dev server to start on http://localhost:1420/...
```

### Root Cause

`tauri dev` runs [`beforeDevCommand`](https://v2.tauri.app/reference/config/#beforedevcommand) and loads the app from [`build.devUrl`](https://v2.tauri.app/reference/config/#devurl). The message means that the CLI is still waiting for a dev server at that URL, for example because Vite stopped with an error or listens on another port.

### Solution

First run `npm run dev` by itself as a diagnostic and fix the reported Vite error. Then stop that process and run `npm run tauri dev` again. Do not leave two Vite servers running: `beforeDevCommand` already owns the development server in the normal workflow.

**Lesson:** Run the frontend dev server alone to see its error, then stop it before the next `npm run tauri dev`.

## Problem 3: Port 1420 Is Already in Use

### Symptom

The Vite dev server exits at startup instead of serving port 1420, the port in `build.devUrl`.

### Root Cause

Another process already uses the port, and with [`strictPort: true`](https://vite.dev/config/server-options#server-strictport) Vite exits in that case instead of trying the next one. Tauri waits for the host and port in `build.devUrl`, so Vite must not silently move to another port.

### Solution

Prefer freeing port 1420. If the application must use 5174, change `server.port` in the existing `vite.config.js` to `5174` (keep `strictPort: true`) and update **the corresponding value** in Tauri:

In `src-tauri/tauri.conf.json`, change the corresponding value:

```json
{
  "build": {
    "devUrl": "http://localhost:5174/"
  }
}
```

**Lesson:** `server.port` in Vite and `build.devUrl` in Tauri must name the same port.

## Troubleshooting Tips

1. **Clean Build**
```bash
cd src-tauri
cargo clean
cd ..
npm run tauri dev
```

2. **Check Dependencies**
```bash
npm install
cd src-tauri
cargo check
```

3. **Inspect Build Artifacts**
   After a production build, run these from the project root, with only the `file` line that matches your setup.
```bash
# create-tauri-app project: the Cargo package has the project name
file src-tauri/target/release/my-tauri-app
# manual path: `tauri init` names the Cargo package `app`
file src-tauri/target/release/app
find src-tauri/target/release/bundle \( -type d -o -type f \) | sed -n '1,80p'
```

Cargo creates the native binary with executable permissions. A routine `chmod +x` should not be necessary; if permissions were lost while copying an artifact, fix the packaging or transfer process and re-check signing rather than masking it in the source build.

## Results

`npm run tauri dev` opens the app window.

![The My Tauri App window showing the Vite + React starter page](/assets/img/posts/tauri-setup/my_tauri_app.png)

![Terminal output of the Vite 5.4.11 dev server at http://localhost:3000/](/assets/img/posts/tauri-setup/esbuild.png)
_An older capture from November 2024: Vite 5.4.11 on port 3000. This guide uses port 1420._

## Limitations

- The `package.json` above is not a version pin for all time. A Vue choice produces different framework/plugin dependencies, and later scaffolder releases may select newer versions.
- Distribution outside the App Store also requires signing and notarization. See the [official distribution guide](https://v2.tauri.app/distribute/).
- The official Tauri Vite configuration also recommends `clearScreen: false`, ignoring `src-tauri` in Vite's watcher, and mobile-host/HMR settings when developing on physical devices. See the [Tauri Vite guide](https://v2.tauri.app/start/frontend/vite/) for the complete configuration.

## Conclusion

1. `create-tauri-app` sets up the frontend, `src-tauri/`, and their configuration in one step; `npx tauri init` adds Tauri to an existing Vite app.
2. The Vite port and `build.devUrl` must agree. Keep `strictPort: true` so that Vite does not move to another port.
3. Change the `com.tauri.dev` identifier before `tauri build`, which rejects the default.

`npm run tauri dev` runs the app, and `npm run tauri build` bundles it.

## Resources

- **Node.js**: [download page](https://nodejs.org/en/download)
- **Rust**: [install page](https://www.rust-lang.org/tools/install)
- **Tauri**: [Vite guide](https://v2.tauri.app/start/frontend/vite/), [configuration reference](https://v2.tauri.app/reference/config/), [distribution guide](https://v2.tauri.app/distribute/), [`tauri build` identifier check](https://github.com/tauri-apps/tauri/blob/tauri-cli-v2.13.1/crates/tauri-cli/src/build.rs#L190-L195)
- **Vite**: [server options](https://vite.dev/config/server-options)
