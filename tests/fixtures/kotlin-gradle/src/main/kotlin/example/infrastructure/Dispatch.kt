package example.infrastructure

import example.domain.Order

object Dispatch {
    fun fee(order: Order): Int {
        val units = order.units
        val distance = order.distance
        require(units > 0 && distance >= 0)
        var fee = 5
        if (distance > 10) fee += 2
        if (distance > 20) fee += 3
        if (distance > 30) fee += 4
        if (distance > 40) fee += 5
        if (distance > 50) fee += 6
        if (distance > 60) fee += 7
        if (distance > 70) fee += 8
        if (distance > 80) fee += 9
        if (distance > 90) fee += 10
        if (units > 3) fee += 2
        if (units > 6) fee += 3
        if (units > 9) fee += 4
        if (units > 12) fee += 5
        if (units > 15) fee += 6
        if (units > 18) fee += 7
        if (units > 21) fee += 8
        return fee
    }
}
