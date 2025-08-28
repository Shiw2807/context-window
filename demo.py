"""
Demo script to test the Log Ingestion Microservice
Run this after starting the service with: python main.py
"""
import requests
import json
import time
from datetime import datetime

BASE_URL = "http://localhost:8000"

def test_service():
    """Test the log ingestion service with various log formats"""
    
    print("🚀 Testing Log Ingestion Microservice")
    print("=" * 50)
    
    # Test health check
    print("\n1. Testing health check...")
    response = requests.get(f"{BASE_URL}/")
    print(f"Health check: {response.json()}")
    
    # Test log ingestion with different formats
    test_logs = [
        {
            "name": "Standard Format",
            "data": {
                "timestamp": "2024-01-15T10:30:00Z",
                "service": "user-service",
                "level": "ERROR",
                "message": "Failed to authenticate user",
                "user_id": "12345"
            }
        },
        {
            "name": "ELK Stack Format",
            "data": {
                "@timestamp": "2024-01-15T10:31:00.000Z",
                "source": "payment-service",
                "severity": "WARN",
                "msg": "High response time detected",
                "response_time": 5000
            }
        },
        {
            "name": "Unix Timestamp Format",
            "data": {
                "time": int(time.time()),
                "app": "notification-service",
                "priority": "INFO",
                "text": "Email sent successfully",
                "recipient": "user@example.com"
            }
        },
        {
            "name": "Custom Format",
            "data": {
                "datetime": datetime.now().isoformat(),
                "component": "api-gateway",
                "log_level": "ERROR",
                "description": "Rate limit exceeded",
                "client_ip": "192.168.1.100"
            }
        },
        {
            "name": "Minimal Format",
            "data": {
                "service_name": "database-service",
                "message": "Connection pool exhausted"
            }
        }
    ]
    
    print("\n2. Testing log ingestion...")
    for i, log_entry in enumerate(test_logs, 1):
        print(f"\n   {i}. {log_entry['name']}")
        response = requests.post(
            f"{BASE_URL}/logs",
            json={"data": log_entry["data"]}
        )
        
        if response.status_code == 200:
            result = response.json()
            normalized = result["normalized_data"]
            print(f"      ✅ Success - Service: {normalized['service_name']}, Level: {normalized['log_level']}")
        else:
            print(f"      ❌ Failed - {response.status_code}: {response.text}")
    
    # Add some more error logs for statistics
    print("\n3. Adding additional error logs for statistics...")
    error_logs = [
        {"service": "user-service", "level": "ERROR", "message": "Database connection failed"},
        {"service": "user-service", "level": "ERROR", "message": "Invalid token"},
        {"service": "payment-service", "level": "ERROR", "message": "Payment gateway timeout"},
        {"service": "payment-service", "level": "WARNING", "message": "Slow payment processing"},
        {"service": "notification-service", "level": "WARNING", "message": "Email queue full"},
    ]
    
    for log_data in error_logs:
        requests.post(f"{BASE_URL}/logs", json={"data": log_data})
    
    print("   ✅ Added additional logs")
    
    # Test source_type filtering
    print("\n4. Testing source_type filtering...")
    
    # Test logs with different source types
    source_type_logs = [
        {
            "name": "Application Log",
            "data": {
                "timestamp": "2024-01-15T10:35:00Z",
                "service": "web-app",
                "level": "INFO",
                "message": "User logged in successfully",
                "source_type": "application"
            }
        },
        {
            "name": "System Log",
            "data": {
                "timestamp": "2024-01-15T10:36:00Z",
                "service": "system-monitor",
                "level": "WARNING",
                "message": "High CPU usage detected",
                "type": "system"
            }
        },
        {
            "name": "Audit Log",
            "data": {
                "timestamp": "2024-01-15T10:37:00Z",
                "service": "audit-service",
                "level": "INFO",
                "message": "Permission granted for user action",
                "log_type": "audit"
            }
        }
    ]
    
    # Test filtering by application logs only
    print("   📋 Testing application log filtering...")
    for log_entry in source_type_logs:
        response = requests.post(
            f"{BASE_URL}/logs?source_type=application",
            json={"data": log_entry["data"]}
        )
        
        if response.status_code == 200:
            result = response.json()
            if result["status"] == "success":
                print(f"      ✅ {log_entry['name']} - Accepted")
            else:
                print(f"      🚫 {log_entry['name']} - Filtered (detected: {result.get('detected_source_type', 'None')})")
        else:
            print(f"      ❌ {log_entry['name']} - Error: {response.status_code}")
    
    # Test without filtering (should accept all)
    print("   📋 Testing without filtering...")
    for log_entry in source_type_logs:
        response = requests.post(
            f"{BASE_URL}/logs",
            json={"data": log_entry["data"]}
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"      ✅ {log_entry['name']} - Accepted")
        else:
            print(f"      ❌ {log_entry['name']} - Error: {response.status_code}")
    
    # Test statistics endpoint
    print("\n5. Testing statistics endpoint...")
    response = requests.get(f"{BASE_URL}/stats")
    if response.status_code == 200:
        stats = response.json()
        print(f"   📊 Total services: {stats['total_services']}")
        print("   📈 Service statistics:")
        for service_stat in stats["stats"]:
            print(f"      - {service_stat['service_name']}: "
                  f"{service_stat['error_count']} errors, "
                  f"{service_stat['warning_count']} warnings, "
                  f"{service_stat['total_logs']} total logs")
    else:
        print(f"   ❌ Failed to get stats - {response.status_code}: {response.text}")
    
    # Test service-specific logs
    print("\n6. Testing service-specific log retrieval...")
    response = requests.get(f"{BASE_URL}/logs/user-service?limit=5")
    if response.status_code == 200:
        logs = response.json()
        print(f"   📋 Found {logs['log_count']} logs for user-service")
        for log in logs["logs"][:3]:  # Show first 3
            print(f"      - {log['timestamp']}: [{log['log_level']}] {log['message'][:50]}...")
    else:
        print(f"   ❌ Failed to get service logs - {response.status_code}: {response.text}")
    
    # Test retention policy management
    print("\n7. Testing retention policy management...")
    
    # Get current policies
    print("   📋 Current retention policies:")
    response = requests.get(f"{BASE_URL}/retention/policies")
    if response.status_code == 200:
        policies = response.json()
        print(f"      Total policies: {policies['total_policies']}")
        for policy in policies["policies"][:3]:  # Show first 3
            print(f"      - {policy['log_level']} logs for '{policy['service_name']}': {policy['retention_days']} days")
    
    # Add a custom retention policy
    print("   ➕ Adding custom retention policy...")
    custom_policy = {
        "log_level": "ERROR",
        "service_name": "critical-service",
        "retention_days": 365
    }
    response = requests.post(f"{BASE_URL}/retention/policies", json=custom_policy)
    if response.status_code == 200:
        print("      ✅ Custom policy added successfully")
    else:
        print(f"      ❌ Failed to add policy: {response.status_code}")
    
    # Preview cleanup
    print("   🔍 Previewing retention cleanup...")
    response = requests.get(f"{BASE_URL}/retention/preview")
    if response.status_code == 200:
        preview = response.json()
        print(f"      📊 Current total logs: {preview['current_total_logs']}")
        print(f"      🗑️  Logs to delete: {preview['total_logs_to_delete']}")
        if preview["preview_results"]:
            print("      📋 Cleanup preview:")
            for result in preview["preview_results"][:2]:  # Show first 2
                print(f"         - {result['logs_to_delete']} logs older than {result['retention_days']} days")
    
    # Manual cleanup (if there are logs to delete)
    if preview.get("total_logs_to_delete", 0) > 0:
        print("   🧹 Performing manual cleanup...")
        response = requests.post(f"{BASE_URL}/retention/cleanup")
        if response.status_code == 200:
            cleanup_stats = response.json()
            print(f"      ✅ Cleanup completed: {cleanup_stats['logs_deleted']} logs deleted")
            print(f"      ⏱️  Duration: {cleanup_stats['cleanup_duration_seconds']:.2f}s")
        else:
            print(f"      ❌ Cleanup failed: {response.status_code}")
    else:
        print("      ℹ️  No logs to clean up at this time")
    
    print("\n" + "=" * 50)
    print("🎉 Demo completed! Features demonstrated:")
    print("   ✅ Log ingestion with multiple formats")
    print("   ✅ Source type filtering")
    print("   ✅ Statistics and analytics")
    print("   ✅ Service-specific log retrieval")
    print("   ✅ Retention policy management")
    print("   ✅ Automatic log cleanup")
    print("\n📚 Check the API documentation at http://localhost:8000/docs")
    print("🔧 Retention policies run automatically every hour")

if __name__ == "__main__":
    try:
        test_service()
    except requests.exceptions.ConnectionError:
        print("❌ Could not connect to the service. Make sure it's running on http://localhost:8000")
        print("   Start the service with: python main.py")