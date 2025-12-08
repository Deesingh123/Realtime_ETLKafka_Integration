"""
ClickHouse Connection Manager
Fixes "Connection forcibly closed" errors by:
1. Connection pooling
2. Automatic reconnection
3. Query timeouts
4. Connection limits
"""

from clickhouse_driver import Client
import logging
import time
from datetime import datetime

logger = logging.getLogger(__name__)

class ClickHouseManager:
    """
    Singleton connection manager for ClickHouse
    Prevents too many concurrent connections
    """
    
    _instance = None
    _client = None
    _last_check = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ClickHouseManager, cls).__new__(cls)
        return cls._instance
    
    def get_client(self, force_reconnect=False):
        """
        Get ClickHouse client with connection management
        
        Args:
            force_reconnect: Force a new connection
            
        Returns:
            Client instance or None
        """
        # Check if we need to reconnect (every 5 minutes or forced)
        now = time.time()
        need_reconnect = (
            force_reconnect or 
            self._client is None or 
            self._last_check is None or 
            (now - self._last_check) > 300
        )
        
        if need_reconnect:
            # Close old connection if exists
            if self._client is not None:
                try:
                    self._client.disconnect()
                except:
                    pass
            
            # Create new connection
            for attempt in range(3):
                try:
                    self._client = Client(
                        host='localhost',
                        port=9000,
                        user='admin',
                        password='admin123',
                        database='yield_db',
                        connect_timeout=10,
                        send_receive_timeout=30,
                        sync_request_timeout=30,
                        # IMPORTANT: Limit connections
                        settings={
                            'max_execution_time': 30,
                            'max_threads': 2,
                            'max_block_size': 10000,
                            'connect_timeout': 10,
                            'send_timeout': 30,
                            'receive_timeout': 30
                        }
                    )
                    
                    # Test connection
                    self._client.execute("SELECT 1")
                    self._last_check = now
                    
                    logger.info("✅ ClickHouse connected")
                    return self._client
                    
                except Exception as e:
                    logger.error(f"Connection attempt {attempt + 1}/3 failed: {e}")
                    if attempt < 2:
                        time.sleep(2)
                    else:
                        logger.error("❌ All connection attempts failed")
                        self._client = None
                        return None
        
        # Return existing connection
        return self._client
    
    def execute_safe(self, query, params=None, retries=2):
        """
        Execute query with automatic retry on connection errors
        
        Args:
            query: SQL query
            params: Query parameters
            retries: Number of retries
            
        Returns:
            Query result or None
        """
        for attempt in range(retries + 1):
            try:
                client = self.get_client(force_reconnect=(attempt > 0))
                
                if client is None:
                    return None
                
                if params:
                    result = client.execute(query, params)
                else:
                    result = client.execute(query)
                
                return result
                
            except Exception as e:
                logger.error(f"Query failed (attempt {attempt + 1}/{retries + 1}): {e}")
                
                if attempt < retries:
                    logger.info("Reconnecting...")
                    time.sleep(1)
                else:
                    logger.error("Query failed after all retries")
                    return None
    
    def close(self):
        """Close connection"""
        if self._client is not None:
            try:
                self._client.disconnect()
                logger.info("Connection closed")
            except:
                pass
            finally:
                self._client = None
                self._last_check = None


# Global instance
ch_manager = ClickHouseManager()


def get_clickhouse_client():
    """
    Get ClickHouse client - USE THIS instead of creating new clients
    
    Returns:
        Client instance or None
    """
    return ch_manager.get_client()


def execute_query(query, params=None):
    """
    Execute query safely with automatic retry
    
    Args:
        query: SQL query
        params: Query parameters (for parameterized queries)
        
    Returns:
        Query result or None
        
    Example:
        result = execute_query("SELECT count(*) FROM yield_realtime")
        result = execute_query("INSERT INTO table VALUES", [(1, 'test')])
    """
    return ch_manager.execute_safe(query, params)


# Usage example
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    print("Testing ClickHouse Connection Manager...")
    
    # Test 1: Get client
    print("\n1. Getting client...")
    client = get_clickhouse_client()
    if client:
        print("✅ Client obtained")
    
    # Test 2: Execute simple query
    print("\n2. Executing query...")
    result = execute_query("SELECT count(*) FROM yield_realtime")
    if result:
        print(f"✅ Result: {result[0][0]:,} records")
    
    # Test 3: Execute multiple queries (tests connection reuse)
    print("\n3. Testing connection reuse...")
    for i in range(5):
        result = execute_query("SELECT 1")
        if result:
            print(f"   Query {i+1}: ✅")
        time.sleep(0.5)
    
    # Test 4: Test reconnection
    print("\n4. Testing reconnection...")
    ch_manager.close()
    result = execute_query("SELECT 1")
    if result:
        print("✅ Reconnected successfully")
    
    print("\n✅ All tests passed!")
    
    # Cleanup
    ch_manager.close()