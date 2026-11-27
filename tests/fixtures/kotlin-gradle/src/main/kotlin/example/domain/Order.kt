package example.domain

import example.infrastructure.Dispatch

class Order(val units: Int, val distance: Int) {
    fun quote(): Int = Dispatch.fee(this)
}
