from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from myrmex.core.auth_manager import (
    detect_accounts_status,
    link_cli_provider,
    test_provider_connection,
    unlink_cli_provider,
)
from myrmex.core.canary_guard import compile_all_modules
from myrmex.core.memory import AgentMemory
from myrmex.core.paths import (
    APP_ROOT,
    create_profile,
    delete_profile,
    get_active_profile,
    get_myrmex_home,
    list_profiles,
    set_active_profile,
)
from myrmex.core.secrets_vault import delete_api_key, masked_keys_summary, set_api_key
from myrmex.core.updater import apply_auto_update, check_for_updates, get_local_version_info, set_update_channel, set_update_repo


def _print_help() -> None:
    info = get_local_version_info()
    print(f"Myrmex Studio CLI v{info.get('version', '0.9.0-beta.1')} (Perfil activo: {get_active_profile()})")
    print(f"Datos aislados en: {get_myrmex_home()}\n")
    print("Uso:")
    print("  myrmex studio                                  Inicia Myrmex Studio (Web UI)")
    print("  myrmex profile list                            Lista perfiles/agentes independientes")
    print("  myrmex profile new <nombre> [rol]              Crea un perfil limpio con su propia DB y claves")
    print("  myrmex profile use <id>                        Cambia el perfil activo")
    print("  myrmex profile delete <id>                     Elimina un perfil no predeterminado")
    print("  myrmex key list                                Lista proveedores API (enmascarados)")
    print("  myrmex key set <proveedor> <api_key>           Guarda API key cifrada en el perfil activo")
    print("  myrmex key del <proveedor>                     Elimina API key del perfil activo")
    print("  myrmex key test <proveedor>                    Prueba conectividad del proveedor")
    print("  myrmex auth status                             Muestra estado de cuentas API y CLI del perfil")
    print("  myrmex auth link <agy|claude|codex|ollama>     Vincula un CLI local en el perfil activo")
    print("  myrmex auth unlink <agy|claude|codex|ollama>   Desvincula un CLI local del perfil activo")
    print("  myrmex projects                                Lista proyectos del perfil activo")
    print("  myrmex register <nombre> <ruta> [stack]        Registra un proyecto en el perfil activo")
    print("  myrmex unregister <nombre>                     Desvincula un proyecto del perfil activo")
    print("  myrmex tasks <proyecto>                        Lista cola de tareas de un proyecto")
    print("  myrmex task <proyecto> \"<titulo>\" [\"<desc>\"]  Encola una tarea")
    print("  myrmex del-task <id>                           Elimina una tarea por ID")
    print("  myrmex update check|apply                      Busca o aplica actualizaciones GitHub Releases")
    print("  myrmex update channel <stable|beta>            Cambia canal de actualizaciones")
    print("  myrmex update repo <usuario/repositorio>       Configura repositorio de actualizaciones")
    print("  myrmex doctor                                  Diagnostica entorno, compilacion y seguridad")
    print("  myrmex version                                 Muestra version instalada")


def _cmd_studio() -> int:
    return subprocess.run([sys.executable, "-m", "myrmex.ui.anthill_web"], cwd=str(APP_ROOT)).returncode


def _cmd_profile(args: list[str]) -> int:
    sub = args[0].lower() if args else "list"
    if sub == "list":
        for p in list_profiles():
            mark = "*" if p["active"] else " "
            sec = "claves:SI" if p["has_secrets"] else "claves:NO"
            print(f" {mark} {p['id']:<18} | {p['name']:<22} | {p['role']:<20} | {sec}")
        return 0
    if sub == "new" and len(args) >= 2:
        role = " ".join(args[2:]) if len(args) >= 3 else "Agente Independiente"
        ok, msg, _ = create_profile(args[1], role)
        print(f"[{'OK' if ok else 'ERROR'}] {msg}")
        return 0 if ok else 1
    if sub == "use" and len(args) >= 2:
        ok, msg = set_active_profile(args[1])
        print(f"[{'OK' if ok else 'ERROR'}] {msg}")
        return 0 if ok else 1
    if sub in {"delete", "del", "rm"} and len(args) >= 2:
        ok, msg = delete_profile(args[1])
        print(f"[{'OK' if ok else 'ERROR'}] {msg}")
        return 0 if ok else 1
    _print_help()
    return 1


def _cmd_key(args: list[str]) -> int:
    sub = args[0].lower() if args else "list"
    if sub == "list":
        print(f"Boveda cifrada del perfil '{get_active_profile()}':")
        for prov, masked in masked_keys_summary():
            print(f"  {prov:<16}: {masked}")
        return 0
    if sub == "set" and len(args) >= 3:
        ok, msg = set_api_key(args[1], args[2])
        print(f"[{'OK' if ok else 'ERROR'}] {msg}")
        return 0 if ok else 1
    if sub in {"del", "delete", "rm"} and len(args) >= 2:
        ok, msg = delete_api_key(args[1])
        print(f"[{'OK' if ok else 'ERROR'}] {msg}")
        return 0 if ok else 1
    if sub == "test" and len(args) >= 2:
        ok, msg = test_provider_connection(args[1])
        print(f"[{'OK' if ok else 'ERROR'}] {msg}")
        return 0 if ok else 1
    _print_help()
    return 1


def _cmd_auth(args: list[str]) -> int:
    sub = args[0].lower() if args else "status"
    if sub == "status":
        print(f"Cuentas del perfil '{get_active_profile()}':")
        for acc in detect_accounts_status():
            st = "CONECTADO" if acc["authenticated"] else "PENDIENTE"
            print(f"  [{st:<9}] {acc['id']:<15} ({acc['kind']}) - {acc['detail']}")
        return 0
    if sub == "link" and len(args) >= 2:
        ok, msg = link_cli_provider(args[1])
        print(f"[{'OK' if ok else 'ERROR'}] {msg}")
        return 0 if ok else 1
    if sub == "unlink" and len(args) >= 2:
        ok, msg = unlink_cli_provider(args[1])
        print(f"[{'OK' if ok else 'ERROR'}] {msg}")
        return 0 if ok else 1
    _print_help()
    return 1


def _cmd_update(args: list[str]) -> int:
    sub = args[0].lower() if args else "check"
    if sub == "check":
        st = check_for_updates(force=True)
        print(f"Version actual : v{st.get('current_version')}")
        print(f"Ultima version : v{st.get('latest_version')} (canal: {st.get('channel')}, repo: {st.get('repo')})")
        print(f"Actualizable   : {'SI' if st.get('update_available') else 'NO'}")
        if st.get("release_notes"):
            print(f"Notas          : {st.get('release_notes')}")
        if st.get("error"):
            print(f"Aviso          : {st.get('error')}")
        return 0
    if sub == "apply":
        ok, msg = apply_auto_update()
        print(f"[{'OK' if ok else 'INFO'}] {msg}")
        return 0 if ok else 1
    if sub == "channel" and len(args) >= 2:
        ok, msg = set_update_channel(args[1])
        print(f"[{'OK' if ok else 'ERROR'}] {msg}")
        return 0 if ok else 1
    if sub == "repo" and len(args) >= 2:
        ok, msg = set_update_repo(args[1])
        print(f"[{'OK' if ok else 'ERROR'}] {msg}")
        return 0 if ok else 1
    _print_help()
    return 1


def _cmd_doctor() -> int:
    info = get_local_version_info()
    ok_c, msg_c = compile_all_modules(APP_ROOT)
    hook_ok = (APP_ROOT / ".git" / "hooks" / "pre-commit").exists()
    connected = [a["id"] for a in detect_accounts_status() if a["authenticated"]]
    print(f"Myrmex Studio : v{info.get('version')} ({info.get('channel')})")
    print(f"Codigo raiz   : {APP_ROOT}")
    print(f"Datos usuario : {get_myrmex_home()} (fuera del repo Git)")
    print(f"Perfil activo : {get_active_profile()} ({len(list_profiles())} perfil/es)")
    print(f"Cuentas activ : {', '.join(connected) if connected else 'ninguna (inicio limpio)'}")
    print(f"Compilacion   : {'PASS' if ok_c else 'FAIL'} - {msg_c}")
    print(f"Git Hook Guard: {'INSTALADO' if hook_ok else 'NO INSTALADO'}")
    return 0 if ok_c else 1


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    if not args or args[0].lower() in {"ui", "studio", "shell", "monitor"}:
        return _cmd_studio()

    cmd = args[0].lower()
    if cmd in {"-h", "--help", "help"}:
        _print_help()
        return 0
    if cmd in {"-v", "--version", "version"}:
        info = get_local_version_info()
        print(f"Myrmex Studio v{info.get('version', '0.9.0-beta.1')} ({info.get('repo', 'WingDingsPapu/myrmex-studio')})")
        return 0
    if cmd == "profile":
        return _cmd_profile(args[1:])
    if cmd == "key":
        return _cmd_key(args[1:])
    if cmd == "auth":
        return _cmd_auth(args[1:])
    if cmd == "update":
        return _cmd_update(args[1:])
    if cmd == "doctor":
        return _cmd_doctor()

    mem = AgentMemory()
    if cmd == "projects":
        wss = mem.list_workspaces()
        if not wss:
            print(f"Perfil '{get_active_profile()}' sin proyectos registrados.")
            return 0
        for w in wss:
            print(f"  {w['name']:<22} | {w['stack']:<12} | {w['path']}")
        return 0
    if cmd == "register" and len(args) >= 3:
        name = args[1]
        path = str(Path(args[2]).resolve())
        stack = args[3] if len(args) >= 4 else "generic"
        mem.register_workspace(name, path, stack)
        print(f"[OK] Proyecto '{name}' registrado en perfil '{get_active_profile()}' ({path}).")
        return 0
    if cmd in {"unregister", "remove", "del-project"} and len(args) >= 2:
        if mem.remove_workspace(args[1]):
            print(f"[OK] Proyecto '{args[1]}' desvinculado.")
            return 0
        print(f"[ERROR] No existe el proyecto '{args[1]}'.")
        return 1
    if cmd == "tasks" and len(args) >= 2:
        for t in mem.list_tasks(args[1]):
            print(f"#{t['id']:<4} [{t['status']:<11}] (P:{t['priority']}) {t['title']}")
        return 0
    if cmd == "task" and len(args) >= 3:
        desc = args[3] if len(args) >= 4 else args[2]
        tid = mem.add_task(args[1], args[2], desc, priority=20)
        print(f"[OK] Tarea #{tid} encolada en '{args[1]}': {args[2]}")
        return 0
    if cmd == "del-task" and len(args) >= 2 and args[1].isdigit():
        ok = mem.delete_task(int(args[1]))
        print(f"[OK] Tarea #{args[1]} eliminada." if ok else "[ERROR] Tarea no encontrada.")
        return 0 if ok else 1

    _print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
