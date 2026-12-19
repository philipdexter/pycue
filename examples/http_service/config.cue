// The schema defines a complete, validated service configuration.
#Route: {
	status:  *200 | 400 | 403 | 404 | 503
	message: string
}

#Config: {
	name:        string & !=""
	environment: "development" | "production"

	server: {
		host: *"127.0.0.1" | (string & !="")
		port: *8080 | (int & >=1024 & <=65535)
		url:  "http://\(host):\(port)"
	}

	logging: {
		level: *"INFO" | "DEBUG" | "WARNING" | "ERROR"
	}

	routes: {
		[=~"^/[A-Za-z0-9/_-]*$"]: #Route
	}

	// Production may not use debug logging.
	if environment == "production" {
		logging: level: "INFO" | "WARNING" | "ERROR"
	}
}

// Common settings are unified with each environment's overrides.
#Common: #Config & {
	name: "catalog"
	routes: {
		"/":       {message: "Welcome to the catalog"}
		"/health": {message: "ok"}
	}
}

environments: {
	development: #Common & {
		environment: "development"
		logging: level:   "DEBUG"
		routes: "/debug": {message: "Development mode"}
	}

	production: #Common & {
		environment: "production"
		server: port: 8081
		routes: "/debug": {
			status:  403
			message: "Debugging is disabled in production"
		}
	}
}
