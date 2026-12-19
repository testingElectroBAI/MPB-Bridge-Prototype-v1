plugins {
    id("com.android.application")
}

android {
    namespace = "com.mpbridge"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.mpbridge"
        minSdk = 24
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
    }
}

dependencies {
    implementation("androidx.work:work-runtime-ktx:2.12.0")
}
