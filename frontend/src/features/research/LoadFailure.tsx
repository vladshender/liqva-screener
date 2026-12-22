import { ApiError, errorLabel } from '../../api/client';

export function requestFailure(error: unknown, context?: 'study-preflight') {
  if (error instanceof ApiError) {
    if (context === 'study-preflight' && error.code === 'job_busy') {
      return {message: 'Сервер досліджень зайнятий. Повторіть перевірку пізніше.', code: error.code};
    }
    return {message: error.code === 'not_found' ? 'Запуск не знайдено.' : errorLabel(error, false), code: error.code};
  }
  return error instanceof Error && error.message === 'invalid_response'
    ? {message: 'Відповідь сервера має неправильний формат.', code: error.message}
    : {message: errorLabel(error)};
}

export function LoadFailure({error, retry}: {error: unknown; retry: () => void}) {
  const failure = requestFailure(error);
  const message = failure.code === 'invalid_response' ? failure.message + ' Результат не показано.' :
    failure.code === 'not_found' ? 'Збережений запуск не знайдено.' :
    failure.code === 'study_unavailable' ? 'Збережений результат або його файли недоступні чи пошкоджені.' : failure.message;
  return <div className="research-message"><p className="error" role="alert">{message}</p>
    {failure.code && <details><summary>Технічні деталі</summary><code>{failure.code}</code></details>}
    <button onClick={retry}>Повторити запит</button></div>;
}
