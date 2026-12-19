@echo off
rem Opens OpenCode with the local model in its own copy of the project. Development only.
cd /d "%~dp0..\..\KaiYou-AI-local" || (echo The folder KaiYou-AI-local is missing, see LOCAL_MODELS.md & pause & exit /b 1)
opencode --standalone
