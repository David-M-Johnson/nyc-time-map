# Mapping New York City, 1660–2026

[**Explore the atlas**](https://nycmap.davidmcqueston.com/) · [Historical maps](https://nycmap.davidmcqueston.com/?year=1854&lon=-74.0063&lat=40.70834&zoom=1&original=1) · [Sources and methods](docs/methods.md)

[![Lower Manhattan in 1854, with Broadway running from the Battery past City Hall Park and piers lining both rivers](docs/images/lower-manhattan-1854.jpg)](https://nycmap.davidmcqueston.com/?year=1854&lon=-74.0063&lat=40.70834&zoom=1&original=0)

The idea for this project came from a lecture at Cornell Tech on using computer vision to match points on different maps. I figured that, given how many times people have mapped New York, it would be fun to pick a block and see how far back I could follow it.

One of my favorite examples is [the Metropolitan Museum of Art in 1880](https://nycmap.davidmcqueston.com/?year=1880&lon=-73.96365&lat=40.77949&zoom=3.5&original=0). Scroll down the timeline on the right and watch the museum grow. The city’s building record for the Met is missing a construction year. Even if it had one, which year would you use?

I found [a plan showing when each wing was added](docs/validation.md#following-a-building) and used it to [approximate the outline of the museum in 19 stages](scripts/museum.py) between 1880 and 1987.

## How it works

I used Python, OpenCV and Shapely to line up the maps and compare building outlines from one survey to the next. The TypeScript viewer draws the city on a canvas and lets you move through the years in either direction.

Click a building to see where its dates came from. A house that first shows up on an 1854 map could easily have been there for decades. If you know more about a building than I do, I’d love to hear about it.

## Run locally

Run these commands from the project root with Node.js 24 and npm.

```sh
npm ci
npm run dev
```

The repository includes about 1.3 GB of prepared map data. You can run the atlas without Python or an API key.

[Build and test](docs/development.md) · [Data checks and limitations](docs/validation.md) · [Source catalog](public/sources.json)
