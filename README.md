# Profile API

A REST API that creates profiles by aggregating data from multiple external APIs (Genderize, Agify, and Nationalize).

## Features

- Create profiles with name classification data
- Idempotent profile creation (same name returns existing profile)
- Filter profiles by gender, country, and age group
- SQLite database for data persistence
- UUID v7 for unique identifiers
- CORS enabled for cross-origin requests

## Endpoints

### Create Profile
```
POST /api/profiles
Content-Type: application/json

{
  "name": "ella"
}
```

### Get Single Profile
```
GET /api/profiles/{id}
```

### Get All Profiles
```
GET /api/profiles
GET /api/profiles?gender=male
GET /api/profiles?country_id=US
GET /api/profiles?age_group=adult
GET /api/profiles?gender=female&country_id=NG
```

### Delete Profile
```
DELETE /api/profiles/{id}
```

## Classification Rules

- **Age Groups**:
  - 0-12: child
  - 13-19: teenager
  - 20-59: adult
  - 60+: senior

- **Nationality**: Country with highest probability from Nationalize API

## Local Development

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Run the application:
```bash
python app.py
```

The server will start on `http://localhost:5000`

## Deployment

### Railway/Heroku
1. Push to GitHub
2. Connect repository to Railway/Heroku
3. Deploy

### Environment Variables
- `PORT`: Server port (default: 5000)
- `DATABASE_PATH`: SQLite database path (default: profiles.db)

## External APIs Used

- [Genderize API](https://api.genderize.io) - Gender prediction
- [Agify API](https://api.agify.io) - Age prediction
- [Nationalize API](https://api.nationalize.io) - Nationality prediction

## Tech Stack

- Python 3.x
- Flask
- SQLite
- Gunicorn (production server)
