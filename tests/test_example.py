"""Exercise the documented two-service example through the installed CLI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def test_installed_cli_traces_the_rabbitmq_example(tmp_path):
    root = Path(__file__).resolve().parents[1] / "examples" / "rabbitmq-routing"
    cache = tmp_path / "cache"
    env = dict(os.environ, GRAPHIFY_ROOT=str(root), GRAPHIFY_CACHE=str(cache),
               GRAPHIFY_TRANSCRIPTS="")
    env.pop("PYTHONPATH", None)

    def run(*args):
        return subprocess.run(
            [sys.executable, "-m", "graphify", *args],
            cwd=tmp_path, env=env, capture_output=True, text=True,
            check=True, timeout=30,
        )

    # Run outside the checkout so imports must resolve to the installed package.
    run("build", "--summary", str(cache / "ARCHITECTURE_GRAPH.md"))
    records = json.loads(run("--json", "key", "orders.events.completed").stdout)
    assert len(records) == 1
    key = records[0]
    assert key["key"] == "orders.events.completed"
    assert [p["service"] for p in key["publishers"]] == ["orders"]
    assert {(s["service"], s["via"]) for s in key["subscribers"]} == {
        ("billing", "queueBind"), ("billing", "dispatch"),
    }
    assert {p["type"] for p in key["payloads"]} == {"OrderCompleted"}

    missing = subprocess.run(
        [sys.executable, "-m", "graphify", "--json", "key", "missing.events.key"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30,
    )
    assert missing.returncode != 0
    assert "no routing key matching" in missing.stderr


def test_publisher_uses_broker_behavior_and_receiver_type(tmp_path):
    from shutil import copytree

    example = Path(__file__).resolve().parents[1] / "examples" / "rabbitmq-routing"
    root = tmp_path / "example"
    copytree(example, root)
    sources = root / "orders/src/main/kotlin/demo"
    broker = sources / "OrdersMessageBroker.kt"
    broker.write_text(broker.read_text().replace(
        "fun sendOrderCompleted", "fun publishOrderCompleted"
    ).replace(
        "    fun publishOrderCompleted",
        """    fun publishOther(payload: OrderCompleted) {
        publish(exchangeName, "runtime.value", payload)
    }

    fun publishOrderCompleted""",
    ))
    (sources / "OrdersUseCase.kt").write_text("""package demo.orders

import demo.events.OrderCompleted

class OrdersUseCase(private val messageBroker: OrdersMessageBroker, private val other: Other) {
    fun complete(orderId: String) {
        messageBroker.publishOrderCompleted(OrderCompleted(orderId))
        messageBroker.publishOther(OrderCompleted(orderId))
        other.publishOrderCompleted(OrderCompleted(orderId))
    }
}

class Other {
    fun publishOrderCompleted(payload: OrderCompleted) {}
    fun use(payload: OrderCompleted) {
        this.publishOrderCompleted(payload)
    }
}
""")
    cache = tmp_path / "cache"
    env = dict(os.environ, GRAPHIFY_ROOT=str(root), GRAPHIFY_CACHE=str(cache),
               GRAPHIFY_TRANSCRIPTS="")
    env.pop("PYTHONPATH", None)

    def run(*args):
        return subprocess.check_output(
            [sys.executable, "-m", "graphify", *args],
            cwd=tmp_path, env=env, text=True, timeout=30,
        )

    run("build", "--summary", str(cache / "ARCHITECTURE_GRAPH.md"))
    result, = json.loads(run("--json", "key", "orders.events.completed"))
    assert [(p["service"], p["via"]) for p in result["publishers"]] == [
        ("orders", "publishOrderCompleted")
    ]
    assert {s["via"] for s in result["subscribers"]} == {"queueBind", "dispatch"}
    assert [p["type"] for p in result["payloads"]] == ["OrderCompleted"]
    stats = json.loads((cache / "meta.json").read_text())["stats"]
    assert stats["publish_call_sites_in_source"] == 1
    assert stats["publish_coverage_pct"] == 100
    assert stats["broker_methods_without_static_key"] == 1


def test_typed_top_level_handler_traces_delayed_publish(tmp_path):
    root = tmp_path / "workspace"
    for repo in ("billing", "notifications"):
        (root / repo).mkdir(parents=True)
        (root / repo / "settings.gradle.kts").write_text(f'rootProject.name = "{repo}"\n')
    (root / "billing/Billing.kt").write_text("""package example.billing

enum class RoutingKey(val key: String) {
    INVOICE_DUE("invoice.due"),
}

data class InvoiceDue(val invoiceId: String)
interface RabbitMQMessageBroker

class BillingBroker(private val publishAt: (String, InvoiceDue) -> Unit) : RabbitMQMessageBroker {
    fun scheduleInvoice(payload: InvoiceDue) {
        publishAt(RoutingKey.INVOICE_DUE.key, payload)
    }
}
fun handleInvoice(broker: BillingBroker, id: String) {
    broker.scheduleInvoice(InvoiceDue(id))
}
""")
    (root / "notifications/NotificationTopology.kt").write_text("""package example.notifications

import example.billing.RoutingKey

open class RabbitMQFactoryImpl
class NotificationTopology : RabbitMQFactoryImpl() {
    val keys = listOf(RoutingKey.INVOICE_DUE)
}
""")
    cache = tmp_path / "cache"
    env = dict(os.environ, GRAPHIFY_ROOT=str(root), GRAPHIFY_CACHE=str(cache),
               GRAPHIFY_TRANSCRIPTS="")
    env.pop("PYTHONPATH", None)

    subprocess.run([sys.executable, "-m", "graphify", "build", "--summary",
                    str(cache / "ARCHITECTURE_GRAPH.md")],
                   cwd=tmp_path, env=env, capture_output=True, check=True, timeout=30)
    output = subprocess.check_output(
        [sys.executable, "-m", "graphify", "--json", "key", "invoice.due"],
        cwd=tmp_path, env=env, text=True, timeout=30,
    )
    result, = json.loads(output)
    assert [(p["service"], p["via"]) for p in result["publishers"]] == [
        ("billing", "scheduleInvoice")
    ]
    assert [(s["service"], s["via"]) for s in result["subscribers"]] == [
        ("notifications", "queueBind")
    ]
    assert [p["type"] for p in result["payloads"]] == ["InvoiceDue"]
