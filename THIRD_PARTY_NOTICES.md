# Third-party notices

These notices cover third-party materials used by Bodhastra AI. Each license applies to its respective component.

## Files supplied with the source

- **Manrope**. The [WOFF2 font](public/fonts/manrope.woff2) credits the Manrope Project Authors (2019). The [SIL Open Font License 1.1](public/fonts/manrope-LICENSE.txt) accompanies it in the source and browser build.
- **Qwen3**. The [Modelfile](Modelfile.bodhastra) adapts the template supplied with [Ollama’s Qwen3 4B model](https://ollama.com/library/qwen3:4b) from Alibaba’s Qwen team. Bodhastra AI changes the assistant response prefix and thinking block for normal mode and supplies generation parameters. The model (Copyright 2024 Alibaba Cloud) carries the [Apache License 2.0](licenses/Qwen3-Apache-2.0.txt). Weights are downloaded separately. Run `ollama show --license qwen3:4b` to inspect the installed copy.
- **Ollama**. The local runtime is installed separately. See the [Ollama source license](https://github.com/ollama/ollama/blob/main/LICENSE) (MIT).

## Browser build

[Third-party license texts](public/THIRD_PARTY_LICENSES.txt) are copied to the root of the Vite build alongside the `fonts/` directory. Keep both with distributed builds.

| Component | Use | License |
| --- | --- | --- |
| React, React DOM and Scheduler | Interface rendering | MIT |
| Lucide React | Interface icons | ISC, with MIT-licensed portions from [Feather](https://github.com/feathericons/feather/blob/main/LICENSE) |
| markdown-to-jsx | Markdown rendering | MIT |
| Highlight.js | Syntax highlighting and GitHub theme | BSD-3-Clause |
| Tailwind CSS | Generated styles | MIT |
| Vite | Browser runtime helpers | MIT |

## Build tools and backend

[package.json](package.json) lists the direct JavaScript dependencies. Vite, @vitejs/plugin-react, Tailwind CSS and @tailwindcss/vite use MIT licenses. [package-lock.json](package-lock.json) records versions and declared licenses for the full npm dependency tree, including optional platform packages.

[backend/requirements.txt](backend/requirements.txt) specifies compatible version ranges. These versions come from the tested environment.

| Package | Tested version | License |
| --- | --- | --- |
| FastAPI | 0.168.4 | MIT |
| HTTPX | 0.29.0 | BSD-3-Clause |
| Pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| Uvicorn | 0.58.0 | BSD-3-Clause |

The source release excludes installed dependencies. If distributing an environment or installer, review the license files for the exact versions included, including transitive dependencies such as pydantic-core (MIT), certifi (MPL-2.0) and typing-extensions (PSF-2.0).
