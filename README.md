# LifeOS

A local-first personal dashboard for tasks and daily habits. LifeOS is deliberately simple: no accounts, no analytics, no cloud dependency. Your data stays in a local SQLite database.

## Features

- Create, complete, and delete tasks
- Create daily habits and record today's check-ins
- At-a-glance task and habit completion statistics
- Responsive browser interface
- JSON API documented at `/docs`
- Local SQLite storage

## Requirements

- Python 3.10+

## Run locally

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. API documentation is available at http://127.0.0.1:8000/docs.

## API

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/tasks` | List tasks |
| POST | `/api/tasks` | Create task: `{"title":"Read 10 pages"}` |
| PATCH | `/api/tasks/{id}` | Update completion: `{"done":true}` |
| DELETE | `/api/tasks/{id}` | Delete task |
| GET | `/api/habits` | List habits and today's status |
| POST | `/api/habits` | Create habit: `{"name":"Walk"}` |
| POST | `/api/habits/{id}/checkin` | Check in today |
| GET | `/api/summary` | Dashboard counters |

## Data and privacy

The database is created as `lifeos.db` in the project root. It is excluded from Git. No data is sent to a remote service. Back up this file to preserve your data.

## Development

```bash
pip install -r requirements-dev.txt
pytest
```

## Roadmap

- [ ] Goals and milestones
- [ ] Notes and full-text search
- [ ] Calendar view
- [ ] Data export and import
- [ ] Optional encrypted backups
- [ ] Keyboard and screen-reader accessibility review

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Please open an issue before large changes.

## License

MIT. See [LICENSE](LICENSE).
