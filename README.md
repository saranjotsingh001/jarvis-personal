# Jarvis Personal

[Open Jarvis](https://saranjotsingh001.github.io/jarvis-personal/)

Use **Enable Hey Jarvis** in a compatible browser, allow microphone access and say “Hey Jarvis, explain gravity.” Keep the tab open for listening.

The hosted interface downloads a small open-weight language model when you send your first message. Inference runs in your browser using WebLLM and WebGPU. Internet access is needed for the initial download. Chat messages last for the current tab session.

## Windows companion

[Download the Windows companion](https://saranjotsingh001.github.io/jarvis-personal/Jarvis-Desktop.zip), extract all files together and double-click `Start-Jarvis.cmd` with Python 3 installed. Keep the console open and enter commands on the local page. Try **Open calculator**. Voice and desktop actions require the local companion. The desktop learning check also needs a running local model server with OpenAI-compatible endpoints. Set JARVIS_API to its base URL (default http://127.0.0.1:8000/v1).

The current companion opens at http://127.0.0.1:8766/. Older versions used port 8765.

## Original framework

The `framework/` folder preserves the original OpenJarvis project at commit `7eea87d17475d6078a6bea33a2e9fbc585961971`, including its source, tests, examples and license. The Windows companion and hosted web app live in `desktop/` and `docs/`.

## Updates

GitHub Pages publishes the docs folder from main. Desktop updates are available by downloading the latest source and restarting the companion. Personal learning data stays in the user's home directory.
