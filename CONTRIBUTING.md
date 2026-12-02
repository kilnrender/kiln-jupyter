# Contributing to kiln-jupyter

Thanks for your interest in Kiln! Bug reports, docs fixes and pull requests are all welcome.

- **Questions:** [GitHub Discussions](https://github.com/kilnrender/kiln-render/discussions) of the main Kiln repository
- **Bugs in the widget:** [open an issue](https://github.com/kilnrender/kiln-jupyter/issues/new/choose)
- **Rendering problems and datasets that don't load:** [kiln-render issues](https://github.com/kilnrender/kiln-render/issues/new/choose), since the widget uses the same renderer
- **Security issues:** please report them privately, see [SECURITY.md](SECURITY.md)

## Development

You need Python 3.9 or newer and a browser with WebGPU.

```bash
pip install -e ".[dev]" numpy
jupyter lab examples/quickstart.ipynb
```

The widget is `src/kiln_render/widget.js`; it loads Kiln from jsDelivr at the version pinned in `KILN_URL`.

Before opening a pull request, run the tests:

```bash
pytest
```

## Pull requests

- Keep each pull request to one change. For larger changes, open an issue first so we can agree on the approach.
- Add tests for logic changes, and update the README when behavior or options change.
- For visible changes, include screenshots.

## License

By contributing, you agree that your contribution is licensed under the [Apache License 2.0](LICENSE).
