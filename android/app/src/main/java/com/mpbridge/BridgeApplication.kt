package com.mpbridge

import android.app.Application


class BridgeApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        SyncScheduler.ensurePeriodic(this)
    }
}
