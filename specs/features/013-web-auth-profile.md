# FEAT-013: Веб-аутентификация и профиль

## Метаданные

- **Код:** FEAT-013
- **Статус:** Implemented
- **Дата:** 2026-12-28
- **Область:** frontend (React 19 + Vite + React Router)
- **Связанные документы:**
  [ADR-002](../architecture/ADR-002-data-model.md),
  [api-v2.md](../contracts/api-v2.md),
  [error-catalog.md](../contracts/error-catalog.md),
  [FEAT-002](002-public-profile.md),
  [FEAT-007](007-web-field-handlers.md),
  [RFC-003](../rfc/003-fastapi.md),
  [RFC-005](../rfc/005-errors.md),
  [RFC-008](../rfc/008-datetime.md),
  [RFC-009](../rfc/009-health.md),
  [RFC-010](../rfc/010-idempotency.md),
  [RFC-013](../rfc/013-security.md),
  [RFC-014](../rfc/014-pagination.md),
  [001-deferred-hardening.md](../tasks/001-deferred-hardening.md),
  [аудит от 2026-12-28](../audit/2026-12-28-spec-compliance.md),
  [frontend/README.md](../../frontend/README.md),
  [frontend/TESTING_LOG.md](../../frontend/TESTING_LOG.md).
- **Реализация:**
  - маршруты и оболочка: [App.tsx](../../frontend/src/app/App.tsx),
    [AppShell.tsx](../../frontend/src/app/AppShell.tsx);
  - сессия и API:
    [AuthProvider.tsx](../../frontend/src/features/auth/AuthProvider.tsx),
    [auth-context.ts](../../frontend/src/features/auth/auth-context.ts),
    [authApi.ts](../../frontend/src/features/auth/authApi.ts),
    [tokenStorage.ts](../../frontend/src/shared/auth/tokenStorage.ts),
    [client.ts](../../frontend/src/shared/api/client.ts);
  - экраны и формы входа/регистрации:
    [AuthPage.tsx](../../frontend/src/features/auth/AuthPage.tsx),
    [LoginForm.tsx](../../frontend/src/features/auth/LoginForm.tsx),
    [RegisterForm.tsx](../../frontend/src/features/auth/RegisterForm.tsx),
    [validation.ts](../../frontend/src/features/auth/validation.ts),
    [authErrors.ts](../../frontend/src/features/auth/authErrors.ts),
    [PasswordField.tsx](../../frontend/src/features/auth/components/PasswordField.tsx);
  - маршрутные guard-компоненты:
    [RequireAuth.tsx](../../frontend/src/features/auth/RequireAuth.tsx),
    [GuestOnly.tsx](../../frontend/src/features/auth/GuestOnly.tsx);
  - профиль:
    [ProfilePage.tsx](../../frontend/src/features/profile/ProfilePage.tsx),
    [ProfileEditPage.tsx](../../frontend/src/features/profile/ProfileEditPage.tsx),
    [profileForm.ts](../../frontend/src/features/profile/profileForm.ts),
    [profileErrors.ts](../../frontend/src/features/profile/profileErrors.ts),
    [validation.ts](../../frontend/src/features/profile/validation.ts),
    [geography.ts](../../frontend/src/features/profile/geography.ts);
  - общие формы и логирование:
    [useForm.ts](../../frontend/src/shared/forms/useForm.ts),
    [FormField.tsx](../../frontend/src/shared/components/FormField.tsx),
    [SelectField.tsx](../../frontend/src/shared/components/SelectField.tsx),
    [clientLogger.ts](../../frontend/src/shared/logging/clientLogger.ts),
    [logError.ts](../../frontend/src/shared/logging/logError.ts);
  - тесты: `frontend/src/features/auth/`, `frontend/src/features/profile/`,
    `frontend/src/shared/api/client.test.ts`,
    `frontend/src/shared/auth/tokenStorage.test.ts`,
    `frontend/src/shared/forms/useForm.test.ts`,
    `frontend/src/shared/components/FormField.test.tsx`,
    `frontend/src/shared/components/SelectField.test.tsx`,
    `frontend/src/shared/logging/logError.test.ts`,
    `frontend/e2e/auth.spec.ts`, `frontend/e2e/profile.spec.ts`.
- **План:** отдельного task-плана нет; формы разработаны по
  [FEAT-007](007-web-field-handlers.md). Ручной чек-лист —
  [frontend/TESTING_LOG.md](../../frontend/TESTING_LOG.md).

## 1. Цель

1. Пользователь ДОЛЖЕН войти по username/email, зарегистрироваться и выйти
   через веб-интерфейс.
2. Пара токенов ДОЛЖНА храниться в `sessionStorage`, переживать перезагрузку
   вкладки и не попадать в `localStorage`, URL и логи.
3. Защищённые маршруты ДОЛЖНЫ требовать вход; гостевые (`/login`,
   `/register`) — перенаправлять уже вошедшего пользователя.
4. Пользователь ДОЛЖЕН просматривать и редактировать профиль, включая
   зависимые поля географии и очистку полей через `clear_fields`.
5. Ошибки ДОЛЖНЫ показываться понятным текстом без `error_code`, `trace_id`,
   stack trace и сырого `error.message`; логи НЕ ДОЛЖНЫ содержать PII,
   пароли, токены и значения полей.
6. Поля и формы ДОЛЖНЫ соответствовать стандарту
   [FEAT-007](007-web-field-handlers.md).

## 2. Область

| Входит | Не входит |
|---|---|
| `/login`, `/register`; формы входа и регистрации | Backend-реализация auth/token/user — [FEAT-011](011-auth-profile-api-keys.md) |
| `/profile`, `/profile/edit`; просмотр и редактирование профиля | Публичный профиль `GET /users/{username}` — [FEAT-002](002-public-profile.md) |
| `RequireAuth`, `GuestOnly`, редиректы и возврат на `from` | Карта событий и создание события — FEAT-008/FEAT-009 |
| `AuthProvider` и восстановление сессии при загрузке | Сброс пароля, подтверждение email, OAuth |
| `sessionStorage`, refresh по `401`, очистка сессии | Хранение токенов в httpOnly-cookie/BFF (будущее решение) |
| Маппинг ошибок и безопасное логирование | Ручной прогон `frontend/TESTING_LOG.md` |
| Зависимая география, `clear_fields`, валидация профиля | Визуальный/адаптивный аудит вне автотестов |
| E2E-сценарии профиля и входа | E2E на реальном backend (сценарии используют mock API) |

## 3. Данные и ограничения

- Токены: `access_token`, `refresh_token`, `token_type` (Bearer),
  `access_expires_at`, `refresh_expires_at` — ответ `TokenPairResponse`.
- Хранилище: ключ `waytorest.auth.tokens` в `window.sessionStorage`. В памяти
  вкладки есть кеш; `localStorage` и URL не используются.
- `GET /api/v2/user/me` возвращает `{user, profile}`; `user` содержит
  `id`, `username`, `email`, `is_active`, `created_at`, `updated_at`;
  `profile` — `country`, `region`, `republic`, `city`, `time_zone`.
- `PATCH /api/v2/user/profile` принимает изменённые поля и `clear_fields`.
- Формы не запрашивают поля профиля при регистрации: отправляются только
  `username`, `email`, `password`.
- Ограничения полей: username 3–150 (латиница, цифры, `.`, `-`, `_`), email
  до 254, пароль 8…72 байта UTF-8, логин 3–254, поля профиля до 100,
  `time_zone` до 64.
- Состояние сессии: `loading` (идёт восстановление), `authenticated`,
  `unauthenticated`. Защищённые экраны не рендерятся до завершения
  восстановления.

## 4. Инварианты

- **INV-F-01.** Пара токенов хранится только в `sessionStorage` под ключом
  `waytorest.auth.tokens`; в `localStorage`, URL, query-параметрах и логах
  токенов быть не должно. Токены переживают перезагрузку вкладки и
  очищаются при закрытии вкладки/выходе.
- **INV-F-02.** Состояние сессии — `loading | authenticated | unauthenticated`.
  При наличии токенов приложение ДОЛЖНО вызвать `GET /user/me`; при ошибке
  восстановления токены очищаются, пользователь становится
  `unauthenticated`. До завершения восстановления защищённые экраны не
  показываются.
- **INV-F-03.** `RequireAuth` при `unauthenticated` перенаправляет на
  `/login` с сохранением исходного пути в `state.from`; `GuestOnly` при
  `authenticated` перенаправляет на безопасный `from` или `/profile`.
  Внешние/protocol-relative адреса (`//host`) из `from` игнорируются.
- **INV-F-04.** Успешный вход: `POST /auth/login` → токены в
  `sessionStorage` → `GET /user/me` → `authenticated`. Регистрация: `POST
  /auth/register` → автоматический вход. Logout: при наличии токенов
  `POST /auth/logout`, локальная сессия очищается в любом случае (даже при
  ошибке сети).
- **INV-F-05.** API-клиент добавляет `Authorization: Bearer <access>`; при
  `401` один раз пытается обновить пару через `POST /token/refresh`,
  повторяет исходный запрос. Параллельные refresh объединяются в один
  запрос. При отклонённом refresh (ошибка ответа или некорректное тело)
  токены очищаются и публикуется событие истечения сессии; сетевой сбой
  refresh возвращается как `NETWORK_ERROR` и не запускает бесконечный цикл.
- **INV-F-06.** Поля и формы соответствуют FEAT-007: `label`, `name`,
  `value`, `onChange`, `onBlur`, `maxLength`, `aria-invalid`,
  `aria-describedby`, `disabled`, `role="alert"` для ошибок. Повторная
  отправка защищена; значения полей не теряются при ошибке; ошибка снимается
  при изменении поля.
- **INV-F-07.** Пользователю не показываются `error.message`, `error_code`,
  `trace_id`, stack trace, SQL, тексты Pydantic и служебные `details`.
  Неизвестная ошибка получает нейтральный fallback; известные коды
  сопоставляются с понятными сообщениями.
- **INV-F-08.** Клиентские логи содержат только безопасные метаданные
  (имя события, поле, HTTP-статус, код ошибки, путь маршрута) и НЕ содержат
  значений полей, паролей, токенов, email, username, тел запросов/ответов и
  сырых сообщений ошибок.
- **INV-F-09.** Редактирование профиля отправляет только изменённые поля;
  очищенное поле передаётся через `clear_fields`, а не пустой строкой.
  Пустой diff не отправляется. После успеха профиль в контексте обновляется,
  и другие экраны не показывают устаревшие данные.
- **INV-F-10.** Зависимые поля географии синхронизированы: для России регион
  и город выбираются из справочника, для других стран — ручной ввод;
  при смене страны/субъекта недопустимый город очищается с явным
  уведомлением и не отправляется; допустимый город сохраняется.
- **INV-F-11.** Формы и сообщения доступны: связанные label/ошибки/подсказки,
  `aria-invalid`, `aria-describedby`, `role="alert"`, видимый фокус,
  управление с клавиатуры; загрузка и ошибка не смешиваются с пустым
  состоянием.
- **INV-F-12.** Валидация профиля: длины country/region/republic/city ≤ 100,
  `time_zone` ≤ 64 и проверяется через `Intl.DateTimeFormat`; серверный
  `INVALID_TIME_ZONE` и `VALIDATION_ERROR` маппятся на поле. Сервер остаётся
  источником истины.

## 5. Бизнес-правила

- **BR-01.** На форме входа `login` (username или email) обрезается по краям,
  пароль НЕ обрезается. На форме регистрации `username` и `email`
  обрезаются, пароль сохраняется как введён. Пароль не логируется.
- **BR-02.** Форма регистрации отправляет только `username`, `email`,
  `password`; поля профиля не запрашиваются. После успеха выполняется
  автологин; если он не удался, показывается отдельное сообщение «Аккаунт
  создан, но автоматический вход не удался…».
- **BR-03.** После входа пользователь возвращается на защищённый маршрут из
  `state.from`, если это безопасный внутренний путь; иначе — на `/profile`.
- **BR-04.** `sessionStorage` выбран как компромисс: сессия переживает
  перезагрузку, но не разделяется между вкладками. Для production с
  повышенными требованиями к XSS токены стоит перенести в httpOnly-cookie
  (BFF/SSR) — см. [frontend/README.md](../../frontend/README.md).
- **BR-05.** Маппинг ошибок: `INVALID_CREDENTIALS`, `USER_INACTIVE`,
  `RATE_LIMIT_EXCEEDED`, `NETWORK_ERROR`, `TOKEN_EXPIRED`, `TOKEN_INVALID`,
  `NOT_AUTHENTICATED`, `AUTO_LOGIN_FAILED` → понятные сообщения формы;
  `USERNAME_TAKEN`/`EMAIL_TAKEN` и `VALIDATION_ERROR` по `loc` → ошибки
  полей. Неизвестный код → нейтральный fallback.
- **BR-06.** Логируются открытие формы, отправка, ошибка валидации, ошибка
  запроса, успешная операция, переключение видимости пароля, смена
  зависимого селекта. В логах — только имена событий/полей и коды, без
  значений и PII.
- **BR-07.** В профиле пустые значения показываются как «Не указано»; после
  сохранения показывается уведомление «Профиль обновлён.». Профиль
  обновляется в общем контексте.
- **BR-08.** Очистка поля профиля выполняется через `clear_fields` (backend
  поддерживает с 2026-12-28); `null`/пустая строка не используются как
  «не менять». Одновременное изменение и очистка одного поля невозможны из
  UI.
- **BR-09.** Часовой пояс профиля проверяется на клиенте (`Intl`) и на
  сервере (`ZoneInfo`); текст ошибки не раскрывает технические единицы.
- **BR-10.** Внешние redirect-адреса из `from` игнорируются; допускается
  только путь, начинающийся с `/` и не с `//`.

## 6. API и поведение

### 6.1. Маршруты

| Маршрут | Доступ | Назначение |
|---|---|---|
| `/login` | `GuestOnly` | Форма входа, вкладка «Вход» |
| `/register` | `GuestOnly` | Форма регистрации, вкладка «Регистрация» |
| `/profile` | `RequireAuth` | Просмотр своего профиля |
| `/profile/edit` | `RequireAuth` | Редактирование профиля |
| `/events/new` | `RequireAuth` | Создание события (FEAT-009) |
| `/` | `RequireAuth` | Редирект на `/profile` |
| `/map` | публичный | Карта событий (FEAT-008) |
| `*` | — | Редирект на `/map` |

### 6.2. Запросы к API

- `POST /api/v2/auth/register` → `201 UserResponse`.
- `POST /api/v2/auth/login` → `200 TokenPairResponse`.
- `GET /api/v2/user/me` → `200 CurrentUserResponse`.
- `POST /api/v2/auth/logout` → `200 MessageResponse`.
- `PATCH /api/v2/user/profile` → `200 UserProfileResponse`.
- `POST /api/v2/token/refresh` → `200 TokenPairResponse` (при `401` от
  защищённого запроса).
- Все ошибки нормализуются в `ApiError` (`status`, `code`, `message`,
  `details`, `traceId`); UI использует только маппинг кода/поля.

### 6.3. Сессия и токены

- `AuthProvider` стартует в `loading`, если в `sessionStorage` есть токены,
  иначе в `unauthenticated`.
- При восстановлении вызывается `GET /user/me`; при ошибке токены
  очищаются.
- `apiRequest` при `401` вызывает `refreshSession()`; несколько параллельных
  вызовов используют один in-flight promise.
- При отклонённом refresh (ошибка ответа/некорректное тело) вызывается
  `tokenStorage.clear()` и событие `waytorest:auth-expired`, на которое
  реагирует `AuthProvider`; сетевой сбой возвращается как `NETWORK_ERROR`.
- Гарантия отсутствия токена в URL: refresh-токен передаётся только в теле
  POST.

### 6.4. Логирование

События (префиксы): `auth.login_*`, `auth.register_*`, `auth.logout_*`,
`auth.session.*`, `form.password_visibility_toggled`, `profile.edit_*`,
`profile.update_*`, `profile.geography_*`, `profile.time_zone_changed`,
`profile.edit_cancelled`. В `logClientError` пишутся только `status` и
`code`; неизвестное исключение — `UNKNOWN_ERROR`.

### 6.5. Доступность

- Ошибки полей связаны с input через `aria-describedby`, имеют
  `aria-invalid="true"` и `role="alert"`.
- Формы отправляются с клавиатуры (кнопка submit/Enter), поля имеют
  `autoComplete` и `inputMode`.
- Во время запроса поля и кнопка имеют `disabled`, форма — `aria-busy`.
- Уведомления об изменении зависимых значений выводятся в `role="status"`.

## 7. Критерии приёмки

- **AC-01.** Поля форм входа/регистрации имеют label, name, value, onChange,
  onBlur, maxLength, autocomplete, aria-invalid/aria-describedby и
  блокируются во время отправки.
- **AC-02.** Форма входа блокирует пустую отправку, показывает ошибки полей,
  обрезает login и сохраняет пароль без trim; проверяет границы длины
  (включая байтовый лимит bcrypt).
- **AC-03.** Форма регистрации обрезает username/email, сохраняет пароль без
  trim, проверяет совпадение паролей, отправляется с клавиатуры по Enter и
  снимает ошибку подтверждения при правке пароля.
- **AC-04.** Ошибки входа (`INVALID_CREDENTIALS`, `RATE_LIMIT_EXCEEDED`,
  `NETWORK_ERROR`, неизвестная ошибка) показываются понятным сообщением без
  `error.message`, `error_code`, `trace_id`, stack trace.
- **AC-05.** Ошибки регистрации (`USERNAME_TAKEN`, `EMAIL_TAKEN`,
  `VALIDATION_ERROR`) маппятся на поля; сырые серверные тексты не
  показываются.
- **AC-06.** Логи форм входа/регистрации/профиля не содержат значений полей,
  паролей, email, username и сырых ошибок.
- **AC-07.** Повторная отправка защищена: во время запроса поля/кнопка
  заблокированы, повторный вызов не создаёт дубль, после ошибки форма
  разблокируется.
- **AC-08.** Успешный вход сохраняет токены, загружает `/user/me` и
  переводит сессию в `authenticated`; ошибка входа очищает локальную
  сессию.
- **AC-09.** При загрузке страницы с токенами выполняется восстановление
  через `/user/me`; при неудаче токены очищаются, состояние —
  `unauthenticated`.
- **AC-10.** Токены хранятся в `sessionStorage` (не в `localStorage`, не в
  URL, не в логах) и переживают перезагрузку вкладки.
- **AC-11.** `RequireAuth`: гость перенаправляется на `/login` с
  сохранением `from`; во время `loading` показывается экран загрузки.
- **AC-12.** `GuestOnly`: вошедший пользователь перенаправляется на
  безопасный `from` или `/profile`; внешние адреса из `from` игнорируются.
- **AC-13.** Logout вызывает `POST /auth/logout` при наличии токенов и в
  любом случае очищает локальные токены и состояние сессии.
- **AC-14.** При `401` API-клиент один раз обновляет пару, повторяет запрос;
  параллельные refresh объединяются; при отклонённом refresh токены
  очищаются и публикуется событие истечения сессии; сетевой сбой refresh
  возвращается как `NETWORK_ERROR` без цикла повторов.
- **AC-15.** `/profile` показывает username, email и поля профиля; пустые
  значения отображаются как «Не указано»; после сохранения показывается
  «Профиль обновлён.».
- **AC-16.** Редактирование профиля отправляет только изменённые поля;
  очищенные поля передаются через `clear_fields`; при отсутствии изменений
  запрос не отправляется.
- **AC-17.** Зависимая география: страна Россия использует справочники
  субъектов/городов, другая страна — ручной ввод; при смене страны или
  субъекта недопустимый город очищается с уведомлением и не отправляется,
  допустимый — сохраняется.
- **AC-18.** Профиль валидирует длины 100/64 и часовой пояс; серверные
  `INVALID_TIME_ZONE` и `VALIDATION_ERROR` маппятся на поле; ошибка формы
  не стирается при правке другого поля; неизвестная ошибка имеет
  нейтральный fallback.
- **AC-19.** Во время сохранения профиля поля и кнопка блокируются, форма
  имеет `aria-busy`, а логи не содержат значений полей.
- **AC-20.** Формы соответствуют FEAT-007 по доступности: label/aria-ошибки,
  `role="alert"`, клавиатурный ввод, видимый фокус; полный ручной
  чек-лист/мобильная проверка остаются в FEAT-007.
- **AC-21.** E2E-сценарий профиля: смена региона/республики очищает
  недопустимый город, показывает уведомление, отправляет корректный payload
  с `clear_fields`, показывает «Профиль обновлён.».

## 8. Доказательства

| Критерий | Инварианты | Доказательство | Тип | Статус |
|---|---|---|---|---|
| AC-01 | INV-F-06, INV-F-11 | `frontend/src/features/auth/LoginForm.test.tsx` (ограничения и blur); `frontend/src/features/auth/RegisterForm.test.tsx` (ограничения полей); `frontend/src/shared/components/FormField.test.tsx`; `frontend/src/shared/components/SelectField.test.tsx` | тест | подтверждено |
| AC-02 | INV-F-06, INV-F-12 | `frontend/src/features/auth/LoginForm.test.tsx` (пустая отправка, обрезанный login); `frontend/src/features/auth/validation.test.ts` (границы логина/пароля и байты bcrypt) | тест | подтверждено |
| AC-03 | INV-F-06 | `frontend/src/features/auth/RegisterForm.test.tsx` (trim, Enter, совпадение паролей); `frontend/src/features/auth/validation.test.ts` | тест | подтверждено |
| AC-04 | INV-F-07 | `frontend/src/features/auth/authErrors.test.ts`; `frontend/src/features/auth/LoginForm.test.tsx` (не раскрывает техническое сообщение) | тест | подтверждено |
| AC-05 | INV-F-07 | `frontend/src/features/auth/authErrors.test.ts`; `frontend/src/features/auth/RegisterForm.test.tsx` (USERNAME_TAKEN, VALIDATION_ERROR) | тест | подтверждено |
| AC-06 | INV-F-08 | `frontend/src/features/auth/LoginForm.test.tsx` (логи без значений); `frontend/src/features/auth/RegisterForm.test.tsx` (логи без персональных данных); `frontend/src/features/profile/ProfileEditPage.test.tsx` (логи без значений); `frontend/src/shared/logging/logError.test.ts` | тест | подтверждено |
| AC-07 | INV-F-06 | `frontend/src/features/auth/LoginForm.test.tsx` (`блокирует поля и кнопку`); `frontend/src/features/auth/RegisterForm.test.tsx` (`блокирует поля и кнопку`); `frontend/src/features/profile/ProfileEditPage.test.tsx` (`блокирует поля и кнопку`); `frontend/src/shared/forms/useForm.test.ts` | тест | подтверждено |
| AC-08 | INV-F-04, INV-F-01, INV-F-02 | `frontend/src/features/auth/AuthProvider.test.tsx` (`успешный вход…`, `ошибка входа…`, `регистрация автоматически…`, `ошибка автологина…`); `frontend/src/features/auth/AuthFlow.test.tsx` | тест | подтверждено |
| AC-09 | INV-F-02, INV-F-01 | `frontend/src/features/auth/AuthProvider.test.tsx` (`восстанавливает сессию…`, `при ошибке восстановления…`, `без токенов…`); `frontend/e2e/auth.spec.ts` (перезагрузка и восстановление) | тест + e2e | подтверждено |
| AC-10 | INV-F-01 | `frontend/src/shared/auth/tokenStorage.test.ts`; `frontend/src/shared/api/client.test.ts` (`не передаёт refresh-токен в URL`, `не логирует токены…`); `frontend/e2e/auth.spec.ts` (ключ `waytorest.auth.tokens`, отсутствие `localStorage`, перезагрузка, URL) | тест + e2e | подтверждено |
| AC-11 | INV-F-03 | `frontend/src/features/auth/RequireAuth.test.tsx`; `frontend/src/features/auth/AuthFlow.test.tsx`; `frontend/e2e/auth.spec.ts` | тест + e2e | подтверждено |
| AC-12 | INV-F-03 | `frontend/src/features/auth/GuestOnly.test.tsx` (безопасный и небезопасный `from`); `frontend/src/features/auth/AuthFlow.test.tsx` | тест | подтверждено |
| AC-13 | INV-F-04 | `frontend/src/features/auth/AuthProvider.test.tsx` (`выход вызывает…`, `ошибка сети при выходе…`, `без токенов не вызывает…`) | тест | подтверждено |
| AC-14 | INV-F-05, INV-F-02 | `frontend/src/shared/api/client.test.ts` (`при 401…`, `объединяет параллельные refresh…`, `при отклонённом refresh…`, `сетевой сбой refresh…`, `не обновляет сессию повторно…`); `frontend/src/features/auth/AuthProvider.test.tsx` (`реагирует на событие истечения сессии`) | тест | подтверждено |
| AC-15 | INV-F-11, INV-F-04 | `frontend/src/features/profile/ProfilePage.test.tsx` (все поля, пустые значения «Не указано», «Профиль обновлён.»); `frontend/src/features/auth/AuthProvider.test.tsx` (`обновляет профиль…`); `frontend/e2e/profile.spec.ts` | тест + e2e | подтверждено |
| AC-16 | INV-F-09 | `frontend/src/features/profile/profileForm.test.ts` (`собирает только изменённые поля`, `clear_fields`); `frontend/e2e/profile.spec.ts` (payload с `clear_fields`) | тест + e2e | подтверждено |
| AC-17 | INV-F-10 | `frontend/src/features/profile/geography.test.ts`; `frontend/src/features/profile/profileForm.test.ts`; `frontend/src/features/profile/ProfileEditPage.test.tsx`; `frontend/e2e/profile.spec.ts` | тест + e2e | подтверждено |
| AC-18 | INV-F-07, INV-F-12 | `frontend/src/features/profile/validation.test.ts`; `frontend/src/features/profile/profileErrors.test.ts`; `frontend/src/features/profile/ProfileEditPage.test.tsx` (`INVALID_TIME_ZONE`, ошибка формы) | тест | подтверждено |
| AC-19 | INV-F-06, INV-F-08 | `frontend/src/features/profile/ProfileEditPage.test.tsx` (`блокирует поля и кнопку` с `aria-busy`, `логирует ... без значений полей`) | тест | подтверждено |
| AC-20 | INV-F-06, INV-F-11 | `frontend/src/features/auth/LoginForm.test.tsx` (`фокусирует логин…`, Enter); `frontend/src/features/auth/RegisterForm.test.tsx` (Enter); `frontend/src/shared/components/FormField.test.tsx`; `frontend/src/shared/components/SelectField.test.tsx`; `frontend/src/features/profile/ProfileEditPage.test.tsx` (`aria-busy`); `frontend/e2e/auth.spec.ts` (видимый фокус, 320 px, профиль и форма) | тест + e2e | подтверждено |
| AC-21 | INV-F-09, INV-F-10, INV-F-11 | `frontend/e2e/profile.spec.ts` (сценарий «редактирование региона не отправляет устаревший город») | e2e | подтверждено (API в e2e замокан) |

## 9. Пробелы и расхождения доказательств

Незакрытых пунктов по AC-01…AC-21 нет: каждый критерий подтверждён
автотестом (unit, компонентным или e2e). Статус — `Implemented`.

Ограничения вне области FEAT-013 (не влияют на статус):

- E2E-сценарии Playwright выполняются на замоканном API; проверка на реальном
  backend вынесена в §11.
- Полный ручной чек-лист [FEAT-007](007-web-field-handlers.md) и
  [frontend/TESTING_LOG.md](../../frontend/TESTING_LOG.md) ведётся в FEAT-007.
  FEAT-013 закрывает автоматически проверяемые пункты AC-20 (клавиатура,
  видимый фокус, 320 px); ручной прогон лога в область FEAT-013 не входит
  (§2, §11).

## 10. Проверки

```bash
cd frontend
npm run typecheck
npm run lint
npm test
npm run build
npm run test:e2e
```

Ожидается: typecheck/lint/build без ошибок, все unit/component-тесты и
e2e-сценарии проходят. Набор тестов включает `AuthProvider`, `tokenStorage`,
`RequireAuth`, `GuestOnly`, `apiRequest`/`refreshSession`, `ProfilePage` и
e2e [auth.spec.ts](../../frontend/e2e/auth.spec.ts) (вход с клавиатуры,
возврат на `from`, 320 px, сохранение сессии после перезагрузки). Ручной
прогон [frontend/TESTING_LOG.md](../../frontend/TESTING_LOG.md) не является
критерием AC этой фичи (§2, §11).

## 11. Не входит

- Backend auth/token/user и хранение API-ключей — [FEAT-011](011-auth-profile-api-keys.md).
- Публичный профиль по `username` — [FEAT-002](002-public-profile.md).
- Карта событий и создание события — FEAT-008/FEAT-009.
- Сброс пароля, подтверждение email, OAuth, MFA.
- Перенос токенов в httpOnly-cookie/BFF; CSRF-защита при cookie-сессии.
- Ручной визуальный/мобильный аудит вне `TESTING_LOG.md`.
- Проверка на реальном backend в Playwright.

## 12. Открытые вопросы

- **DEF-002 (backend) и FEAT-007.** Клиент сохраняет пробелы в пароле
  (FEAT-007 требует не обрезать пароль), но backend удаляет пробелы по краям
  (`str_strip_whitespace`). Нужно согласовать поведение, иначе пароль с
  пробелами будет вести себя по-разному на клиенте и сервере.
- **DEF-003.** `time_zone` при регистрации на backend не валидируется;
  форма регистрации его и не отправляет, но профиль/последующие сценарии
  должны учитывать это ограничение.
- **Хранение токенов.** `sessionStorage` уязвим к XSS; нужен ли переход на
  httpOnly-cookie/BFF и какая политика безопасности для него принимается.
- **Ручной чек-лист и e2e на реальном backend.** Полный ручной чек-лист
  FEAT-007/[frontend/TESTING_LOG.md](../../frontend/TESTING_LOG.md) остаётся
  вне области FEAT-013; e2e входа добавлен, вопрос расширения e2e на
  регистрацию/выход и прогон против реального backend остаётся открытым.
