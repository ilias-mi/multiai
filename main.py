import uvicorn

from multiai import observability
from multiai.api.app import create_app
from multiai.settings import Settings


def main() -> None:
    config = Settings()
    observability.configure(config)
    app = create_app(config)
    observability.instrument(app)
    uvicorn.run(app, host=config.host, port=config.port, log_config=None)


if __name__ == '__main__':
    main()
