package demo.events

enum class RoutingKey(val key: String) {
    ORDERS_COMPLETED("orders.events.completed"),
}

data class OrderCompleted(val orderId: String)
