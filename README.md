# Mapping New York City, 1660–2026

[**Explore the atlas**](https://nycmap.davidmcqueston.com/) · [Historical maps](https://nycmap.davidmcqueston.com/?year=1854&lon=-74.0063&lat=40.70834&zoom=1&original=1) · [Sources and methods](docs/methods.md)

[![Lower Manhattan in 1854, with Broadway running from the Battery past City Hall Park and piers lining both rivers](docs/images/lower-manhattan-1854.jpg)](https://nycmap.davidmcqueston.com/?year=1854&lon=-74.0063&lat=40.70834&zoom=1&original=0)

I got the idea for this project during a lecture at Cornell Tech on using computer vision to match points on different maps. I wanted to see how far back I could follow a single block in New York.

Open [the Met in 1880](https://nycmap.davidmcqueston.com/?year=1880&lon=-73.96365&lat=40.77949&zoom=3.5&original=0) and scroll down the timeline on the right. The city’s building record for the Met is missing a construction year. Even if it had one, which year would you use? I used [a plan showing when each wing was added](docs/validation.md#following-a-building) to [reconstruct the museum in 19 stages](scripts/museum.py).

## How it works

I used Python, OpenCV and Shapely to line up historical maps and compare building outlines across surveys. The TypeScript viewer draws the city on a canvas. When you move the timeline, it can replay changes to the buildings in either direction.

Click a building to see the records behind it. Some dates are estimates. A house that first appears on an 1854 map may have been there for decades.

## Run locally

Run these commands from the project root with Node.js 24 and npm.

```sh
npm ci
npm run dev
```

The repository includes about 1.3 GB of prepared map data. You can run the atlas without Python or an API key.

[Build and test](docs/development.md) · [Data checks and limitations](docs/validation.md) · [Source catalog](public/sources.json)
