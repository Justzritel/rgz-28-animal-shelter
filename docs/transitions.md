# Состояния заявки на усыновление

| Код | Состояние | Описание |
|---|---|---|
| `draft` | Черновик | Кандидат может уточнить данные и отправить заявку куратору. |
| `review` | Первичная проверка | Куратор определяет исход по возрасту кандидата и сведениям об условиях содержания. |
| `checks` | Параллельные проверки | Волонтёр и ветеринар независимо записывают свои результаты. |
| `decision` | Решение куратора | Куратор принимает решение по двум известным результатам. |
| `approved` | Ожидание передачи | Заявка одобрена, куратор может передать животное в течение семи дней. |
| `adopted` | Животное передано | Животное передано кандидату, заявка завершена. |
| `rejected` | Отказ | Куратор отказал из-за возраста или результата проверки. |
| `expired` | Закрыта по сроку | Заявка закрыта после истечения срока передачи. |

Создание выполняет кандидат через POST. Событие `create` добавляется в историю с `from_status = NULL` и `to_status = draft`.

| Текущее состояние | Действие | Роль | Условие | Новое состояние |
|---|---|---|---|---|
| `draft` | `submit` | `candidate` | Данные действительны, при повторной отправке их можно исправить | `review` |
| `review` | `reject` | `curator` | `candidate_age < 18` | `rejected` |
| `review` | `return_for_revision` | `curator` | `candidate_age >= 18` и `housing_confirmed = false` | `draft` |
| `review` | `start_checks` | `curator` | `candidate_age >= 18` и `housing_confirmed = true` | `checks` |
| `checks` | `record_volunteer` | `volunteer` | `volunteer_result` и `vet_result` пусты, передан `result` | `checks` |
| `checks` | `record_volunteer` | `volunteer` | `volunteer_result` пуст, `vet_result` заполнен, передан `result` | `decision` |
| `checks` | `record_vet` | `vet` | `vet_result` и `volunteer_result` пусты, передан `result` | `checks` |
| `checks` | `record_vet` | `vet` | `vet_result` пуст, `volunteer_result` заполнен, передан `result` | `decision` |
| `decision` | `approve` | `curator` | Оба результата равны `true` | `approved` |
| `decision` | `reject` | `curator` | Хотя бы один результат равен `false` | `rejected` |
| `approved` | `handover` | `curator` | Куратор подтверждает передачу | `adopted` |
| `approved` | `expire` | `system` | Таймер BPMN на семь дней, в API истечение вызвано ролью `system` | `expired` |

Состояния `adopted`, `rejected` и `expired` конечные. Заполненный результат проверки может быть положительным или отрицательным. Самопереход сохраняет первый результат в заявке и истории, а второй результат завершает параллельный этап.
