# Myrmex Studio

Orquestador multi-agente autónomo de código con interfaz visual **Myrmex Studio**, **Hormiguero 2.5D**, **Modo Nocturno**, **perfiles completamente aislados** y **actualizaciones automáticas vía GitHub Releases**.

> **Inicio 100 % limpio y privado:** Al descargar o clonar **Myrmex Studio** no viene ninguna API key ni sesión CLI pre-conectada (ni Antigravity, ni Claude, ni Codex, ni Ollama). Cada perfil almacena sus propios proyectos, conversaciones y credenciales cifradas **fuera del repositorio** en `%LOCALAPPDATA%\MyrmexStudio\` (Windows) o `~/.myrmex-studio/` (Linux/macOS).

---

## Arquitectura del Proyecto

```text
myrmex-studio/
├── myrmex/
│   ├── cli.py              CLI oficial (`python -m myrmex` / `myrmex`)
│   ├── core/               Motor de orquestacion, perfiles, boveda DPAPI, memoria SQLite y updater
│   ├── ui/                 Servidor web local, API REST, Studio Desktop, Hormiguero 2.5D y vista movil
│   ├── skills/             Habilidades modulares (verificacion, investigacion, office, 3D, media, audio)
│   └── gates/              Compuertas deterministas de calidad
├── scripts/
│   └── security_guard.py   Escaneo anti-fugas de secretos para hook pre-commit
├── tests/                  Pruebas unitarias automatizadas
├── install.bat             Instalacion rapida en Windows (.venv + dependencias)
├── launch.bat              Lanzador de escritorio Windows (Myrmex Studio)
├── pyproject.toml          Empaquetado estandar Python
└── VERSION.json            Control de versionado y canal de actualizaciones
```

---

## Instalación Rápida

### Windows
```powershell
git clone https://github.com/WingDingsPapu/myrmex-studio.git
cd myrmex-studio
.\install.bat
```
Abre la aplicación con doble clic en **`launch.bat`** o usa la terminal con `.\.venv\Scripts\python.exe -m myrmex help`.

### Linux / macOS
```bash
git clone https://github.com/WingDingsPapu/myrmex-studio.git
cd myrmex-studio
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e . --no-deps
myrmex studio
```

---

## Comandos Principales del CLI

```bash
myrmex studio                              # Abre Myrmex Studio en http://127.0.0.1:8787
myrmex profile list                        # Lista los perfiles/agentes
myrmex profile new trabajo "Backend"       # Crea un perfil limpio e independiente
myrmex profile use trabajo                 # Cambia el perfil activo
myrmex key set gemini_api TU_CLAVE         # Guarda API key cifrada (DPAPI) en el perfil activo
myrmex auth status                         # Revisa estado de APIs y CLIs del perfil activo
myrmex auth link ollama                    # Vincula manualmente un CLI local en el perfil activo
myrmex auth unlink ollama                  # Desvincula un CLI local del perfil activo
myrmex register mi-proyecto ./ruta web     # Registra un proyecto en el perfil activo
myrmex update check                        # Comprueba actualizaciones en GitHub Releases
myrmex doctor                              # Diagnostica instalacion, compilacion y seguridad
```

---

## Pruebas Automatizadas

```bash
python -m unittest discover -s tests -v
```

---

## Licencia

Distribuido bajo licencia **MIT**. Consulta [LICENSE](LICENSE).
