# Switching page

Run `node build.cjs` in the site directory to generate `../docs/index.html`. The build uses Node built-ins only. The HTML includes both Latin variable fonts and their licenses, the CSS, the token figures and the calculator. It makes no requests on load. Run `python3 -B test_costs.py` to compare the embedded arithmetic with the public Python calculator.

| Typeface | Package release | License |
| --- | --- | --- |
| [Newsreader 5.2.5](https://www.npmjs.com/package/@fontsource-variable/newsreader/v/5.2.5) | 2025-03-02 | [OFL 1.1](assets/Newsreader-OFL.txt) |
| [Inter 5.2.5](https://www.npmjs.com/package/@fontsource-variable/inter/v/5.2.5) | 2025-03-02 | [OFL 1.1](assets/Inter-OFL.txt) |

The price comparison uses the idea of [reactive documents](https://worrydream.com/Tangle/). No external code or illustrations are included.

[Playwright and playwright-core 1.55.0](https://www.npmjs.com/package/playwright/v/1.55.0) (Apache-2.0) and [axe-core 4.10.3](https://www.npmjs.com/package/axe-core/v/4.10.3) (MPL-2.0) were separate review tools. The PDF is a Chrome print of the initial page with CSS page size and print backgrounds enabled, no headers or footers. Wait for document.fonts.ready before printing.
