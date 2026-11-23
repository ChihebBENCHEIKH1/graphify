package demo.orders

import demo.events.OrderCompleted
import demo.events.RoutingKey

interface RabbitMQMessageBroker

class OrdersMessageBroker(
    private val exchangeName: String,
    private val publish: (String, String, OrderCompleted) -> Unit,
) : RabbitMQMessageBroker {
    fun sendOrderCompleted(payload: OrderCompleted) {
        publish(exchangeName, RoutingKey.ORDERS_COMPLETED.key, payload)
    }
}
