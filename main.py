"""
FastAPI Microservice for Log Ingestion and Analysis
"""
from fastapi import FastAPI, HTTPException, Depends, Query
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone, timedelta
import json
import logging
import asyncio
from contextlib import asynccontextmanager

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database setup
SQLITE_DATABASE_URL = "sqlite:///./logs.db"
engine = create_engine(SQLITE_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Database Models
class LogEntry(Base):
    __tablename__ = "log_entries"
    
    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, nullable=False)
    service_name = Column(String(255), nullable=False, index=True)
    hostname = Column(String(255), nullable=False, index=True, default="unknown_host")
    log_level = Column(String(50), nullable=False, index=True)
    message = Column(Text, nullable=False)
    raw_data = Column(Text, nullable=True)  # Store original JSON for reference

# Create tables
Base.metadata.create_all(bind=engine)

# Ensure schema migrations for new columns
def ensure_schema():
    """Ensure database schema includes required columns (SQLite simple migration)."""
    from sqlalchemy import text  # noqa: F401 (kept for potential future use)
    # Use an explicit transaction so changes are committed
    with engine.begin() as conn:
        cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(log_entries)")]
        if 'hostname' not in cols:
            conn.exec_driver_sql("ALTER TABLE log_entries ADD COLUMN hostname VARCHAR(255)")
            # Backfill existing rows
            conn.exec_driver_sql(
                """
                UPDATE log_entries
                SET hostname = 'unknown_host'
                WHERE hostname IS NULL
                """
            )

ensure_schema()

# Pydantic Models
class LogInput(BaseModel):
    """Input model for log ingestion - flexible to accept various log formats"""
    data: Dict[str, Any] = Field(..., description="Raw log data as JSON")

class NormalizedLog(BaseModel):
    """Normalized log structure"""
    timestamp: datetime
    service_name: str
    hostname: str
    log_level: str
    message: str

class ServiceStats(BaseModel):
    """Statistics for a service-host pair"""
    service_name: str
    hostname: str
    error_count: int
    warning_count: int
    total_logs: int

class StatsResponse(BaseModel):
    """Response model for stats endpoint"""
    stats: List[ServiceStats]
    total_services: int

class RetentionPolicy(BaseModel):
    """Retention policy configuration"""
    log_level: str = Field(..., description="Log level to apply policy to (ERROR, WARNING, INFO, DEBUG, TRACE, or * for all)")
    service_name: str = Field(..., description="Service name to apply policy to (or * for all services)")
    retention_days: int = Field(..., ge=1, le=3650, description="Number of days to retain logs (1-3650)")

class RetentionStats(BaseModel):
    """Statistics for retention cleanup"""
    total_logs_before: int
    total_logs_after: int
    logs_deleted: int
    cleanup_duration_seconds: float
    policies_applied: List[Dict[str, Any]]

class RetentionPolicyResponse(BaseModel):
    """Response model for retention policy operations"""
    policies: List[RetentionPolicy]
    total_policies: int

# FastAPI app (will be redefined later with lifespan)

# Dependency to get database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Log normalization functions
def normalize_timestamp(raw_data: Dict[str, Any]) -> datetime:
    """Extract and normalize timestamp from various formats"""
    timestamp_fields = ['timestamp', 'time', '@timestamp', 'datetime', 'created_at']
    
    for field in timestamp_fields:
        if field in raw_data:
            timestamp_value = raw_data[field]
            if isinstance(timestamp_value, str):
                # Try to parse various timestamp formats
                try:
                    # ISO format
                    dt = datetime.fromisoformat(timestamp_value.replace('Z', '+00:00'))
                    if dt.tzinfo is not None:
                        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
                    return dt
                except ValueError:
                    try:
                        # Common log format
                        return datetime.strptime(timestamp_value, '%Y-%m-%d %H:%M:%S')
                    except ValueError:
                        try:
                            # Another common format
                            return datetime.strptime(timestamp_value, '%Y-%m-%dT%H:%M:%S')
                        except ValueError:
                            continue
            elif isinstance(timestamp_value, (int, float)):
                # Unix timestamp
                return datetime.fromtimestamp(timestamp_value, tz=timezone.utc).replace(tzinfo=None)
    
    # Default to current time if no valid timestamp found
    logger.warning("No valid timestamp found in log data, using current time")
    return datetime.now(timezone.utc).replace(tzinfo=None)

def normalize_service_name(raw_data: Dict[str, Any]) -> str:
    """Extract service name from various fields"""
    service_fields = ['service', 'service_name', 'application', 'app', 'component', 'source']
    
    for field in service_fields:
        if field in raw_data and raw_data[field]:
            return str(raw_data[field])
    
    # Default service name if none found
    return "unknown_service"

def normalize_hostname(raw_data: Dict[str, Any]) -> str:
    """Extract hostname from various fields"""
    host_fields = ['hostname', 'host', 'node', 'machine', 'host_name']
    for field in host_fields:
        if field in raw_data and raw_data[field]:
            return str(raw_data[field])
    return "unknown_host"

def normalize_log_level(raw_data: Dict[str, Any]) -> str:
    """Extract and normalize log level"""
    level_fields = ['level', 'log_level', 'severity', 'priority']
    
    for field in level_fields:
        if field in raw_data and raw_data[field]:
            level = str(raw_data[field]).upper()
            # Normalize common variations
            if level in ['ERROR', 'ERR', 'FATAL', 'CRITICAL']:
                return 'ERROR'
            elif level in ['WARN', 'WARNING']:
                return 'WARNING'
            elif level in ['INFO', 'INFORMATION']:
                return 'INFO'
            elif level in ['DEBUG', 'DBG']:
                return 'DEBUG'
            elif level in ['TRACE']:
                return 'TRACE'
            else:
                return level
    
    # Default to INFO if no level found
    return 'INFO'

def normalize_message(raw_data: Dict[str, Any]) -> str:
    """Extract message from various fields"""
    message_fields = ['message', 'msg', 'text', 'description', 'event']
    
    for field in message_fields:
        if field in raw_data and raw_data[field]:
            return str(raw_data[field])
    
    # If no specific message field, create a summary
    excluded_fields = {'timestamp', 'time', '@timestamp', 'datetime', 'created_at', 
                      'service', 'service_name', 'application', 'app', 'component', 'source',
                      'host', 'hostname', 'node', 'machine', 'host_name',
                      'level', 'log_level', 'severity', 'priority'}
    
    remaining_data = {k: v for k, v in raw_data.items() if k not in excluded_fields}
    if remaining_data:
        return f"Log data: {json.dumps(remaining_data, default=str)}"
    
    return "No message content found"

def extract_source_type(raw_data: Dict[str, Any]) -> Optional[str]:
    """Extract source type from various fields in log data"""
    source_type_fields = ['source_type', 'type', 'log_type', 'format', 'source_format', 'kind']
    
    for field in source_type_fields:
        if field in raw_data and raw_data[field]:
            return str(raw_data[field]).lower()
    
    return None

def matches_source_type_filter(raw_data: Dict[str, Any], source_type_filter: Optional[str]) -> bool:
    """Check if log data matches the source type filter"""
    if not source_type_filter:
        return True
    
    log_source_type = extract_source_type(raw_data)
    if not log_source_type:
        return False
    
    return log_source_type == source_type_filter.lower()

def normalize_log_data(raw_data: Dict[str, Any]) -> NormalizedLog:
    """Normalize raw log data into consistent schema"""
    return NormalizedLog(
        timestamp=normalize_timestamp(raw_data),
        service_name=normalize_service_name(raw_data),
        hostname=normalize_hostname(raw_data),
        log_level=normalize_log_level(raw_data),
        message=normalize_message(raw_data)
    )

# Log Retention Management
# Default retention policies (can be overridden via API)
DEFAULT_RETENTION_POLICIES = [
    RetentionPolicy(log_level="ERROR", service_name="*", retention_days=90),
    RetentionPolicy(log_level="WARNING", service_name="*", retention_days=60),
    RetentionPolicy(log_level="INFO", service_name="*", retention_days=30),
    RetentionPolicy(log_level="DEBUG", service_name="*", retention_days=7),
    RetentionPolicy(log_level="TRACE", service_name="*", retention_days=3),
]

# In-memory storage for retention policies (in production, use database)
retention_policies: List[RetentionPolicy] = DEFAULT_RETENTION_POLICIES.copy()

def get_applicable_retention_days(service_name: str, log_level: str) -> int:
    """Get the retention days for a specific service and log level"""
    # Find most specific policy first (exact service match)
    for policy in retention_policies:
        if (policy.service_name == service_name and 
            (policy.log_level == log_level or policy.log_level == "*")):
            return policy.retention_days
    
    # Find wildcard service policy
    for policy in retention_policies:
        if (policy.service_name == "*" and 
            (policy.log_level == log_level or policy.log_level == "*")):
            return policy.retention_days
    
    # Default fallback
    return 30

def apply_retention_policies(db: Session) -> RetentionStats:
    """Apply retention policies and clean up old logs"""
    import time
    start_time = time.time()
    
    # Get total logs before cleanup
    total_logs_before = db.query(LogEntry).count()
    
    policies_applied = []
    total_deleted = 0
    
    # Group policies by retention days for efficient cleanup
    retention_groups = {}
    for policy in retention_policies:
        days = policy.retention_days
        if days not in retention_groups:
            retention_groups[days] = []
        retention_groups[days].append(policy)
    
    # Apply each retention period
    for retention_days, policies in retention_groups.items():
        cutoff_date = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=retention_days)
        
        # Build query for this retention period
        query = db.query(LogEntry).filter(LogEntry.timestamp < cutoff_date)
        
        # Apply service and log level filters
        service_conditions = []
        level_conditions = []
        
        for policy in policies:
            if policy.service_name != "*":
                service_conditions.append(policy.service_name)
            if policy.log_level != "*":
                level_conditions.append(policy.log_level)
        
        # If we have specific services, filter by them
        if service_conditions:
            query = query.filter(LogEntry.service_name.in_(service_conditions))
        
        # If we have specific levels, filter by them
        if level_conditions:
            query = query.filter(LogEntry.log_level.in_(level_conditions))
        
        # Count and delete
        logs_to_delete = query.count()
        if logs_to_delete > 0:
            deleted_count = query.delete(synchronize_session=False)
            total_deleted += deleted_count
            
            policies_applied.append({
                "retention_days": retention_days,
                "policies": [p.model_dump() for p in policies],
                "logs_deleted": deleted_count,
                "cutoff_date": cutoff_date.isoformat()
            })
            
            logger.info(f"Deleted {deleted_count} logs older than {retention_days} days")
    
    # Commit the changes
    db.commit()
    
    # Get total logs after cleanup
    total_logs_after = db.query(LogEntry).count()
    
    end_time = time.time()
    duration = end_time - start_time
    
    logger.info(f"Retention cleanup completed: {total_deleted} logs deleted in {duration:.2f}s")
    
    return RetentionStats(
        total_logs_before=total_logs_before,
        total_logs_after=total_logs_after,
        logs_deleted=total_deleted,
        cleanup_duration_seconds=duration,
        policies_applied=policies_applied
    )

# Background task for automatic cleanup
cleanup_task = None

async def periodic_cleanup():
    """Periodic cleanup task that runs every hour"""
    while True:
        try:
            await asyncio.sleep(3600)  # Wait 1 hour
            db = SessionLocal()
            try:
                stats = apply_retention_policies(db)
                if stats.logs_deleted > 0:
                    logger.info(f"Automatic cleanup: {stats.logs_deleted} logs deleted")
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Error in periodic cleanup: {str(e)}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan events"""
    # Startup
    global cleanup_task
    cleanup_task = asyncio.create_task(periodic_cleanup())
    logger.info("Started automatic log retention cleanup task")
    
    yield
    
    # Shutdown
    if cleanup_task:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass
    logger.info("Stopped automatic log retention cleanup task")

# Create FastAPI app with lifespan
app = FastAPI(
    title="Log Ingestion Microservice",
    description="A microservice for ingesting, normalizing, and analyzing JSON logs with automatic log retention",
    version="1.1.0",
    lifespan=lifespan
)

# API Endpoints
@app.get("/")
async def root():
    """Health check endpoint"""
    return {"message": "Log Ingestion Microservice is running", "status": "healthy"}

@app.post("/logs")
async def ingest_log(
    log_input: LogInput, 
    source_type: Optional[str] = Query(
        None, 
        description="Filter logs by source type. Only logs matching this source type will be processed and stored.",
        examples=["application", "system", "audit"]
    ),
    db: Session = Depends(get_db)
):
    """
    Ingest a JSON log entry, normalize it, and store in database.
    
    Optionally filter by source_type - if provided, only logs with matching source_type 
    will be processed and stored. The source_type is extracted from fields like 
    'source_type', 'type', 'log_type', 'format', 'source_format', or 'kind' in the log data.
    """
    try:
        # Check if log matches source type filter
        if not matches_source_type_filter(log_input.data, source_type):
            detected_source_type = extract_source_type(log_input.data)
            logger.info(f"Log filtered out - source_type filter: '{source_type}', detected: '{detected_source_type}'")
            return {
                "status": "filtered",
                "message": f"Log filtered out due to source_type mismatch",
                "filter": source_type,
                "detected_source_type": detected_source_type
            }
        
        # Normalize the log data
        normalized_log = normalize_log_data(log_input.data)
        
        # Create database entry
        db_log = LogEntry(
            timestamp=normalized_log.timestamp,
            service_name=normalized_log.service_name,
            hostname=normalized_log.hostname,
            log_level=normalized_log.log_level,
            message=normalized_log.message,
            raw_data=json.dumps(log_input.data)
        )
        
        # Save to database
        db.add(db_log)
        db.commit()
        db.refresh(db_log)
        
        logger.info(f"Successfully ingested log for service: {normalized_log.service_name}")
        
        return {
            "status": "success",
            "message": "Log ingested successfully",
            "log_id": db_log.id,
            "normalized_data": normalized_log.model_dump()
        }
        
    except Exception as e:
        logger.error(f"Error ingesting log: {str(e)}")
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error processing log: {str(e)}")

@app.get("/stats", response_model=StatsResponse)
async def get_stats(db: Session = Depends(get_db)):
    """
    Get error counts and statistics per service
    """
    try:
        # Query to get stats per service
        from sqlalchemy import func, case
        
        stats_query = db.query(
            LogEntry.service_name,
            LogEntry.hostname,
            func.count().label('total_logs'),
            func.sum(case((LogEntry.log_level == 'ERROR', 1), else_=0)).label('error_count'),
            func.sum(case((LogEntry.log_level == 'WARNING', 1), else_=0)).label('warning_count')
        ).group_by(LogEntry.service_name, LogEntry.hostname).all()
        
        service_stats = []
        for stat in stats_query:
            service_stats.append(ServiceStats(
                service_name=stat.service_name,
                hostname=stat.hostname,
                error_count=stat.error_count or 0,
                warning_count=stat.warning_count or 0,
                total_logs=stat.total_logs
            ))
        
        total_services = len({s.service_name for s in service_stats})
        return StatsResponse(
            stats=service_stats,
            total_services=total_services
        )
        
    except Exception as e:
        logger.error(f"Error retrieving stats: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error retrieving statistics: {str(e)}")

@app.get("/logs/{service_name}")
async def get_logs_by_service(
    service_name: str, 
    limit: int = 100, 
    log_level: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Get logs for a specific service with optional filtering
    """
    try:
        query = db.query(LogEntry).filter(LogEntry.service_name == service_name)
        
        if log_level:
            query = query.filter(LogEntry.log_level == log_level.upper())
        
        logs = query.order_by(LogEntry.timestamp.desc()).limit(limit).all()
        
        return {
            "service_name": service_name,
            "log_count": len(logs),
            "logs": [
                {
                    "id": log.id,
                    "timestamp": log.timestamp,
                    "log_level": log.log_level,
                    "message": log.message
                }
                for log in logs
            ]
        }
        
    except Exception as e:
        logger.error(f"Error retrieving logs for service {service_name}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error retrieving logs: {str(e)}")

# Retention Policy Management Endpoints

@app.get("/retention/policies", response_model=RetentionPolicyResponse)
async def get_retention_policies():
    """
    Get all current retention policies
    """
    return RetentionPolicyResponse(
        policies=retention_policies,
        total_policies=len(retention_policies)
    )

@app.post("/retention/policies")
async def add_retention_policy(policy: RetentionPolicy):
    """
    Add a new retention policy
    """
    try:
        # Validate log level
        valid_levels = ["ERROR", "WARNING", "INFO", "DEBUG", "TRACE", "*"]
        if policy.log_level not in valid_levels:
            raise HTTPException(
                status_code=400, 
                detail=f"Invalid log_level. Must be one of: {', '.join(valid_levels)}"
            )
        
        # Check for duplicate policies
        for existing_policy in retention_policies:
            if (existing_policy.log_level == policy.log_level and 
                existing_policy.service_name == policy.service_name):
                raise HTTPException(
                    status_code=409, 
                    detail=f"Policy already exists for log_level='{policy.log_level}' and service_name='{policy.service_name}'"
                )
        
        retention_policies.append(policy)
        logger.info(f"Added retention policy: {policy.model_dump()}")
        
        return {
            "status": "success",
            "message": "Retention policy added successfully",
            "policy": policy.model_dump()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error adding retention policy: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error adding retention policy: {str(e)}")

@app.put("/retention/policies")
async def update_retention_policy(policy: RetentionPolicy):
    """
    Update an existing retention policy
    """
    try:
        # Validate log level
        valid_levels = ["ERROR", "WARNING", "INFO", "DEBUG", "TRACE", "*"]
        if policy.log_level not in valid_levels:
            raise HTTPException(
                status_code=400, 
                detail=f"Invalid log_level. Must be one of: {', '.join(valid_levels)}"
            )
        
        # Find and update existing policy
        for i, existing_policy in enumerate(retention_policies):
            if (existing_policy.log_level == policy.log_level and 
                existing_policy.service_name == policy.service_name):
                retention_policies[i] = policy
                logger.info(f"Updated retention policy: {policy.model_dump()}")
                return {
                    "status": "success",
                    "message": "Retention policy updated successfully",
                    "policy": policy.model_dump()
                }
        
        raise HTTPException(
            status_code=404, 
            detail=f"Policy not found for log_level='{policy.log_level}' and service_name='{policy.service_name}'"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating retention policy: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error updating retention policy: {str(e)}")

@app.delete("/retention/policies")
async def delete_retention_policy(
    log_level: str = Query(..., description="Log level of the policy to delete"),
    service_name: str = Query(..., description="Service name of the policy to delete")
):
    """
    Delete a retention policy
    """
    try:
        # Find and remove policy
        for i, existing_policy in enumerate(retention_policies):
            if (existing_policy.log_level == log_level and 
                existing_policy.service_name == service_name):
                deleted_policy = retention_policies.pop(i)
                logger.info(f"Deleted retention policy: {deleted_policy.model_dump()}")
                return {
                    "status": "success",
                    "message": "Retention policy deleted successfully",
                    "deleted_policy": deleted_policy.model_dump()
                }
        
        raise HTTPException(
            status_code=404, 
            detail=f"Policy not found for log_level='{log_level}' and service_name='{service_name}'"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting retention policy: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error deleting retention policy: {str(e)}")

@app.post("/retention/cleanup", response_model=RetentionStats)
async def manual_cleanup(db: Session = Depends(get_db)):
    """
    Manually trigger retention policy cleanup
    """
    try:
        stats = apply_retention_policies(db)
        return stats
        
    except Exception as e:
        logger.error(f"Error during manual cleanup: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error during cleanup: {str(e)}")

@app.get("/retention/preview")
async def preview_cleanup(db: Session = Depends(get_db)):
    """
    Preview what logs would be deleted by current retention policies without actually deleting them
    """
    try:
        preview_results = []
        total_to_delete = 0
        
        # Group policies by retention days for efficient preview
        retention_groups = {}
        for policy in retention_policies:
            days = policy.retention_days
            if days not in retention_groups:
                retention_groups[days] = []
            retention_groups[days].append(policy)
        
        # Preview each retention period
        for retention_days, policies in retention_groups.items():
            cutoff_date = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=retention_days)
            
            # Build query for this retention period
            query = db.query(LogEntry).filter(LogEntry.timestamp < cutoff_date)
            
            # Apply service and log level filters
            service_conditions = []
            level_conditions = []
            
            for policy in policies:
                if policy.service_name != "*":
                    service_conditions.append(policy.service_name)
                if policy.log_level != "*":
                    level_conditions.append(policy.log_level)
            
            # If we have specific services, filter by them
            if service_conditions:
                query = query.filter(LogEntry.service_name.in_(service_conditions))
            
            # If we have specific levels, filter by them
            if level_conditions:
                query = query.filter(LogEntry.log_level.in_(level_conditions))
            
            # Count logs that would be deleted
            logs_to_delete = query.count()
            total_to_delete += logs_to_delete
            
            if logs_to_delete > 0:
                preview_results.append({
                    "retention_days": retention_days,
                    "policies": [p.model_dump() for p in policies],
                    "logs_to_delete": logs_to_delete,
                    "cutoff_date": cutoff_date.isoformat()
                })
        
        return {
            "total_logs_to_delete": total_to_delete,
            "preview_results": preview_results,
            "current_total_logs": db.query(LogEntry).count()
        }
        
    except Exception as e:
        logger.error(f"Error during cleanup preview: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error during preview: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)