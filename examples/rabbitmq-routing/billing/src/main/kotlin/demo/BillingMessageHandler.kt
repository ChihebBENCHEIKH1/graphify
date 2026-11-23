package demo.billing

import demo.events.OrderCompleted
import demo.events.RoutingKey

class BillingMessageHandler(private val createInvoice: (OrderCompleted) -> Unit) {
    fun handle(routingKey: String, payload: OrderCompleted) {
        when (routingKey) {
            RoutingKey.ORDERS_COMPLETED.key -> createInvoice(payload)
        }
    }
}
