package demo.orders

import demo.events.OrderCompleted

class OrdersUseCase(private val messageBroker: OrdersMessageBroker) {
    fun complete(orderId: String) {
        messageBroker.sendOrderCompleted(OrderCompleted(orderId))
    }
}
