import { ApiError, errorLabel } from '../../api/client';
import { canImport, type ImportFile, type ImportJob, type ImportProblem, type ImportRow, type Listing } from '../../api/fxImport';
import type { LoadedYear } from '../../api/hypotheses';
import { yearsText } from '../research/hypothesisPresentation';
import { count, plural, readableUtc } from '../research/presentation';

export const EXAMPLE = 'EURUSD_M1_202501020900_202512312000.csv';
export const exportAgain = 'Експортуйте файл із MT5 ще раз.';
type Text = {title: string; fix: string};

/** Files that are not loaded for the server yet; the reserved year is chosen only by hand. */
export const newFiles = (listing: Listing, server: string): ImportFile[] =>
  listing.files.filter(canImport).filter(f => !f.reserved && !f.loaded.includes(server));

const date = (wall: string) => wall.slice(0, 10).split('-').reverse().join('.');
export const fileDates = ({start, end}: ImportFile) => `${date(start)} – ${date(end)}`;
const mib = new Intl.NumberFormat('uk', {maximumFractionDigits: 1});
export const fileSize = (bytes: string) => Number(bytes) < 2 ** 20 / 10 ? 'менше 0,1 МіБ' : `${mib.format(Number(bytes) / 2 ** 20)} МіБ`;
export const filesCount = (n: number) => `${count(n)} ${plural(n, 'файл', 'файли', 'файлів')}`;
const bars = (n: number) => `${count(n)} ${plural(n, 'бар', 'бари', 'барів')}`;

/** «2015–2023, частково 2024». */
export function loadedYearsText(years: LoadedYear[]): string {
  const of = (whole: boolean) => yearsText(years.filter(y => y.whole === whole).map(y => y.year));
  return [of(true), of(false) && `частково ${of(false)}`].filter(Boolean).join(', ') || '—';
}

export const refusedFile: Record<string, Text> = {
  symbol: {title: 'Невідома пара', fix: 'Застосунок її ще не підтримує.'},
  name: {title: 'Назва не схожа на експорт хвилинних барів MT5', fix: `Потрібна назва, яку дає MT5, наприклад ${EXAMPLE}.`},
  size: {title: 'Файл завеликий', fix: 'Межа — 32 МіБ. Експортуйте один рік в один файл.'},
  link: {title: 'Це посилання, а не сам файл', fix: 'Скопіюйте в папку сам файл.'},
  unreadable: {title: 'Файл не вдалося прочитати', fix: 'Закрийте його в інших програмах і оновіть перелік.'},
};

const notExport: Text = {title: 'Це не експорт хвилинних барів MT5 або файл обірвано', fix: exportAgain};
const busyStore: Text = {title: 'Дані саме зараз записує інша програма', fix: 'Дочекайтеся її завершення й повторіть імпорт.'};
const noSpace: Text = {title: 'Недостатньо місця для даних', fix: 'Звільніть місце на диску й повторіть імпорт.'};
const problems: Record<string, Text> = {
  fx_m1_conflict: {title: 'Для тих самих хвилин уже завантажено інші ціни',
    fix: 'Схоже, файл з іншого сервера або MT5 змінив історію після попереднього експорту. Перевірте сервер. Завантажені бари не змінено.'},
  mt5_header_mismatch: notExport, mt5_not_ascii: notExport, mt5_line_endings: notExport,
  mt5_row_limit: {title: 'У файлі немає барів або їх забагато', fix: 'Експортуйте один рік в один файл.'},
  mt5_file_limit: refusedFile.size, mt5_file_link_or_limit: refusedFile.size,
  mt5_file_changed: {title: 'Файл змінився після оновлення переліку', fix: 'Оновіть перелік і виберіть файл ще раз.'},
  mt5_file_unreadable: refusedFile.unreadable,
  disk_capacity: noSpace, disk_free_floor: noSpace,
  owned_by_app_or_headless: busyStore, worker_recovery_busy: busyStore,
  fx_m1_store_unavailable: {title: 'Сховище даних недоступне', fix: 'Перезапустіть застосунок і повторіть імпорт.'},
};
/** What a refusal means and what to do; the code itself belongs to the details. */
export function importProblem({code, row, time_us}: ImportProblem): Text {
  const line = row === null ? '' : ` ${row}`;
  if (code === 'fx_m1_quotes_in_closed_session') return {
    title: `Є котирування, коли ринок закрито${time_us === null ? '' : `: ${readableUtc(time_us)} UTC`}`,
    fix: 'Схоже, вибрано не той сервер. Виберіть сервер, з якого зроблено експорт.'};
  if (code === 'mt5_time_invalid') return {title: `Неможливий час у рядку${line}`, fix: `Файл пошкоджено або вибрано не той сервер. ${exportAgain}`};
  if (code === 'mt5_time_order') return {title: `Порушено порядок часу в рядку${line}`, fix: `Файл пошкоджено. ${exportAgain}`};
  if (code === 'mt5_row_invalid' || code === 'mt5_bar_invalid') return {title: `Пошкоджено рядок${line}`, fix: exportAgain};
  return problems[code] ?? {title: 'Файл не вдалося імпортувати', fix: 'Повторіть імпорт. Якщо не допоможе, передайте код із технічних деталей.'};
}

export function rowText({state, result, error}: ImportRow): string {
  if (state === 'imported') return [`Додано ${bars(result!.added_rows!)}`, `збіглися з наявними: ${count(result!.overlap_rows!)}`,
    result!.closed_rows > 0 && `пропущено святкових котирувань: ${count(result!.closed_rows)}`].filter(Boolean).join(' · ');
  if (state === 'failed') return importProblem(error!).title;
  return {unchanged: 'Уже завантажено, нічого не змінено', importing: 'Імпортується…', waiting: 'Чекає', cancelled: 'Не імпортовано: роботу скасовано'}[state];
}

/** «Файл 3 із 15»: the file being imported, or the last one between two files. */
export function jobPlace({files}: ImportJob): {number: number; total: number; name: string} {
  const current = files.findIndex(f => f.state === 'importing'), next = files.findIndex(f => f.state === 'waiting');
  const index = current >= 0 ? current : next >= 0 ? next : files.length - 1;
  return {number: index + 1, total: files.length, name: files[index].name};
}
export function jobSummary(job: ImportJob): string {
  const number = (state: ImportRow['state']) => job.files.filter(f => f.state === state).length;
  return [`${job.state === 'cancelled' ? 'Скасовано' : 'Готово'}: імпортовано ${filesCount(number('imported'))}`,
    number('unchanged') > 0 && `уже було ${count(number('unchanged'))}`, number('failed') > 0 && `відхилено ${count(number('failed'))}`,
    number('cancelled') > 0 && `не розпочато ${count(number('cancelled'))}`].filter(Boolean).join(', ');
}

const answers: Record<string, string> = {
  mt5_files_changed: 'Файли в папці змінилися. Перелік оновлено: перевірте вибір і натисніть «Імпортувати» ще раз.',
  mt5_inbox_unavailable: 'Папку з файлами MT5 не знайдено.', mt5_inbox_unconfigured: 'Папку для файлів MT5 не налаштовано.',
  job_busy: 'Імпорт уже триває.', fx_m1_store_unavailable: 'Сховище даних недоступне. Перезапустіть застосунок.',
};
export const requestProblem = (error: unknown) => error instanceof ApiError && answers[error.code] || errorLabel(error);
/** The server answered that no job was created; after any other failure the same key asks again. */
export const wasRefused = (error: unknown) => error instanceof ApiError && (error.status === 409 || error.status === 422);
