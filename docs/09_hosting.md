# 9. The online version

The dashboard can run on [Render](https://render.com)'s free plan. `render.yaml` holds all the settings.

## What is different online
| | On your computer | Online |
|---|---|---|
| Data | `data/warehouse.duckdb`, built from the downloads | `public/capital.duckdb`, 10 MB, in this repository |
| Share and index prices | shown as an index since 2020 | left out; the volatility calculated from them stays |
| Data checks on page 1 | run when the page loads | the results from when the file was made |
| Everything else, including the live optimiser | - | the same |

**Why no share prices?** They come from Yahoo Finance, whose terms do not allow publishing them again. An index is the same
price series in other units, so it is left out too. Volatility cannot be turned back into prices.

`src/publish.py` makes the file. It copies only the columns the pages need, without strikes, quantities or market levels, and
stores the finished answer for each chart that reads prices. `tests/test_publish.py` asks both versions for every chart, date and
desk and compares the answers, then checks that the public file has no price column.

After rebuilding the data, run this and commit the new file:
```
.venv/Scripts/python src/publish.py
```

## Put it online
1. Sign in to Render with GitHub, then choose **New > Blueprint** and this repository.
2. Select **Apply**. The first build takes a few minutes. Every later push to GitHub updates the site.

## Limits of the free plan
- It sleeps after 15 minutes without visitors, and the next visitor waits about a minute.
- It has 512 MB of memory; the app used at most 240 MB in my test on Windows.
- It has a tenth of a processor, so moving a slider takes longer than on your computer. Identical questions are remembered.
