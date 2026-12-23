# New York City, 1660–2026

[Explore the atlas](https://nycmap.davidmcqueston.com/) · [Original maps](https://nycmap.davidmcqueston.com/?year=1854&lon=-74.0063&lat=40.70834&zoom=1&original=1) · [How I matched the maps](docs/methods.md)

I wanted to see how far back I could trace a single block in New York.

[![Lower Manhattan in 1854, with Broadway running north from the Battery](docs/images/lower-manhattan-1854.jpg)](https://nycmap.davidmcqueston.com/?year=1854&lon=-74.0063&lat=40.70834&zoom=1&original=0)

Try [the Met in 1880](https://nycmap.davidmcqueston.com/?year=1880&lon=-73.96365&lat=40.77949&zoom=3.5&original=0). Scroll through the years and watch the museum grow. If you had to give the Met a single construction date, which would you pick?

I used [a plan of the wings](docs/validation.md#following-a-building) to [approximate its outline](scripts/museum.py) in 19 stages. Elsewhere, a house could have stood for decades before it appeared on a map. Click a building to see where its dates came from.

## Run locally

You’ll need Node.js 24 and npm. The repo includes about 1.3 GB of prepared maps.

```sh
npm ci
npm run dev
```

[Build and test](docs/development.md) · [Limitations](docs/validation.md) · [Sources](public/sources.json)
