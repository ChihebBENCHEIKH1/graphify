# Trace a RabbitMQ routing key across Kotlin repositories

This example has two sibling repository directories. The `orders` service publishes
`orders.events.completed`. The `billing` service lists that key in its binding
configuration and dispatches it to invoice creation. The Kotlin files are inputs for
static analysis. The example needs Python 3.10+ and a shell.

From the Graphify checkout:

```sh
cd examples/rabbitmq-routing
python3 -m venv .venv
.venv/bin/python -m pip install graphify-cli==0.1.0

export GRAPHIFY_ROOT="$PWD"
export GRAPHIFY_CACHE="$PWD/out"
.venv/bin/graphify root
.venv/bin/graphify build --summary "$GRAPHIFY_CACHE/ARCHITECTURE_GRAPH.md"
.venv/bin/graphify key orders.events.completed
```

The result identifies `OrdersUseCase.kt:7` as the publish call site,
`BillingRabbitMQFactory.kt:8` as the binding and `BillingMessageHandler.kt:9`
as the dispatch branch. The last two locations describe one subscribing service.
The publish payload is `OrderCompleted`.

For machine-readable output:

```sh
.venv/bin/graphify --json key orders.events.completed
```
