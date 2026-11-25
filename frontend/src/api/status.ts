export function healthLabel(value: unknown): string {
  if (typeof value !== 'object' || value === null || !('status' in value) || value.status !== 'ok') {
    return 'Некоректна відповідь сервера';
  }
  return 'Локальний сервер працює';
}
