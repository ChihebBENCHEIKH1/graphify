package demo.billing

import demo.events.RoutingKey

open class RabbitMQFactoryImpl

class BillingRabbitMQFactory : RabbitMQFactoryImpl() {
    val keys = listOf(RoutingKey.ORDERS_COMPLETED)
}
