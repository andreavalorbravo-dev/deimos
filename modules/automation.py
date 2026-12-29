from datetime import datetime
from core.memory import add_reminder, get_pending_reminders, complete_reminder


def add_reminder_action(message: str, time: str | None = None) -> str:
    if not time:
        return "Necesito una fecha/hora para el recordatorio. Ejemplo: 2026-09-08 17:00"
    try:
        remind_at = datetime.strptime(time, "%Y-%m-%d %H:%M")
    except ValueError:
        return "Formato de fecha inválido. Usa: YYYY-MM-DD HH:MM"

    add_reminder(message, remind_at.isoformat())
    return f"Recordatorio creado: '{message}' para {remind_at.strftime('%d/%m/%Y a las %H:%M')}."


def list_reminders() -> str:
    reminders = get_pending_reminders()
    if not reminders:
        return "No tienes recordatorios pendientes."

    lines = ["**Recordatorios pendientes:**"]
    for r in reminders:
        remind_at = datetime.fromisoformat(r["remind_at"])
        lines.append(f"- [{r['id']}] {r['message']} → {remind_at.strftime('%d/%m/%Y %H:%M')}")
    return "\n".join(lines)


def complete_reminder_action(reminder_id: int) -> str:
    complete_reminder(reminder_id)
    return f"Recordatorio {reminder_id} marcado como completado."


def check_reminders() -> list[str]:
    reminders = get_pending_reminders()
    now = datetime.now()
    notifications = []
    for r in reminders:
        remind_at = datetime.fromisoformat(r["remind_at"])
        if remind_at <= now:
            notifications.append(f"⏰ RECORDATORIO: {r['message']}")
            complete_reminder(r["id"])
    return notifications
