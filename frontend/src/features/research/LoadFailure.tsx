import { ApiError, errorLabel } from '../../api/client';

export function LoadFailure({error, retry}: {error: unknown; retry: () => void}) {
  const message = error instanceof Error && error.message === 'invalid_response' ? 'Некоректна відповідь сервера (invalid_response). Результат не показано.' :
    error instanceof ApiError && error.code === 'not_found' ? 'Збережений запуск не знайдено.' :
    error instanceof ApiError && error.code === 'study_unavailable' ? 'Збережений результат або його артефакт недоступний чи пошкоджений.' : errorLabel(error);
  return <div className="research-message"><p className="error" role="alert">{message}</p><button onClick={retry}>Повторити запит</button></div>;
}
