import java.util.Properties

plugins {
    id("com.android.application")
}

// Release signing comes from a properties file outside the repo:
// LIFEOS_KEYSTORE_PROPS=/path/to/keystore.properties (storeFile, storePassword, keyAlias, keyPassword).
val signingProps = System.getenv("LIFEOS_KEYSTORE_PROPS")?.let { path ->
    Properties().apply { file(path).inputStream().use { load(it) } }
}

android {
    namespace = "app.lifeos"
    compileSdk = 35

    defaultConfig {
        applicationId = "app.lifeos"
        minSdk = 24
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
    }

    signingConfigs {
        if (signingProps != null) {
            create("release") {
                storeFile = file(signingProps.getProperty("storeFile"))
                storePassword = signingProps.getProperty("storePassword")
                keyAlias = signingProps.getProperty("keyAlias")
                keyPassword = signingProps.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.findByName("release")
        }
    }

    // The app is one Java file with no libraries; release lint would only download its toolchain.
    lint {
        checkReleaseBuilds = false
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
