from flask import Flask, jsonify, request, render_template, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
import threading
import random
import time
app = Flask(__name__)
app.secret_key = 'ridedispatch_secret_key'
import psycopg2
conn=psycopg2.connect(
    host="localhost",
    database="ridedispatch",
    user="postgres",
    password="Jahnavi@11"
)
cursor=conn.cursor()
cursor.execute('''
    CREATE TABLE IF NOT EXISTS drivers (
        driver_id VARCHAR(10) PRIMARY KEY,
        name VARCHAR(50),
        location VARCHAR(50),
        available BOOLEAN,
        rating DECIMAL(3,2)
    )
''')
cursor.execute('''
    CREATE TABLE IF NOT EXISTS rides (
        ride_id SERIAL PRIMARY KEY,
        driver_id VARCHAR(10),
        pickup VARCHAR(50),
        dropoff VARCHAR(50),
        path TEXT,
        cost DECIMAL(10,2),
        surge DECIMAL(3,2),
        status VARCHAR(20),
        user_id integer,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')
conn.commit()
cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        user_id SERIAL PRIMARY KEY,
        name VARCHAR(50),
        email VARCHAR(50) UNIQUE,
        password VARCHAR(255),
        role VARCHAR(10),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')
conn.commit()
base_graph = {
    'MG_Road':      [('Brigade_Road', 3), ('Koramangala', 5), ('Shivajinagar', 4)],
    'Brigade_Road': [('MG_Road', 3), ('Koramangala', 2), ('Richmond_Town', 4)],
    'Koramangala':  [('MG_Road', 5), ('Brigade_Road', 2), ('HSR_Layout', 3), ('BTM_Layout', 4)],
    'Shivajinagar': [('MG_Road', 4), ('Yeshwanthpur', 6), ('Rajajinagar', 5)],
    'Richmond_Town':[('Brigade_Road', 4), ('Langford_Town', 3)],
    'HSR_Layout':   [('Koramangala', 3), ('BTM_Layout', 2), ('Electronic_City', 8)],
    'BTM_Layout':   [('Koramangala', 4), ('HSR_Layout', 2), ('Bannerghatta', 6)],
    'Yeshwanthpur': [('Shivajinagar', 6), ('Rajajinagar', 3), ('Malleshwaram', 4)],
    'Rajajinagar':  [('Shivajinagar', 5), ('Yeshwanthpur', 3), ('Malleshwaram', 3)],
    'Malleshwaram': [('Yeshwanthpur', 4), ('Rajajinagar', 3)],
    'Langford_Town':[('Richmond_Town', 3), ('Bannerghatta', 5)],
    'Electronic_City': [('HSR_Layout', 8)],
    'Bannerghatta': [('BTM_Layout', 6), ('Langford_Town', 5)]
}
graph ={node: list(edges) for node,edges in base_graph.items()}

cursor.execute("SELECT COUNT(*) FROM drivers")
count = cursor.fetchone()[0]
if count == 0:
    cursor.execute('''
        INSERT INTO drivers (driver_id, name, location, available, rating) VALUES
        ('D1',  'Ravi Kumar',     'MG_Road',        True, 4.8),
        ('D2',  'Suresh Reddy',   'Koramangala',    True, 4.5),
        ('D3',  'Amit Singh',     'BTM_Layout',     True, 4.9),
        ('D4',  'Priya Sharma',   'HSR_Layout',     True, 4.7),
        ('D5',  'Rahul Verma',    'Shivajinagar',   True, 4.6),
        ('D6',  'Neha Patel',     'Yeshwanthpur',   True, 4.3),
        ('D7',  'Kiran Rao',      'Rajajinagar',    True, 4.9),
        ('D8',  'Vijay Nair',     'Richmond_Town',  True, 4.4),
        ('D9',  'Deepak Joshi',   'Malleshwaram',   True, 4.7),
        ('D10', 'Sneha Iyer',     'Brigade_Road',   True, 4.8),
        ('D11', 'Arjun Menon',    'Electronic_City',True, 4.6),
        ('D12', 'Divya Nair',     'Bannerghatta',   True, 4.5),
        ('D13', 'Rohit Sharma',   'Langford_Town',  True, 4.9),
        ('D14', 'Ananya Krishnan','BTM_Layout',     True, 4.3),
        ('D15', 'Vikram Pillai',  'MG_Road',        True, 4.7)
    ''')
    conn.commit()
cursor.execute("SELECT driver_id, location, available, rating FROM drivers")
rows = cursor.fetchall()
drivers = {}
for row in rows:
    drivers[row[0]] = {
        "location": row[1],
        "available": row[2],
        "rating": float(row[3])
    }
active_requests = 0
class MinHeap():
    def __init__(self):
        self.heap=[]
    def push(self,val):
        self.heap.append(val)
        self.heapify_up(len(self.heap)-1)
    def pop(self):
        if len(self.heap)==1:
            return self.heap.pop()
        root=self.heap[0]
        self.heap[0]=self.heap.pop()
        self.heapify_down(0)
        return root
    def heapify_up(self,i):
        parent=(i-1)//2
        if i>0 and self.heap[i][0] < self.heap[parent][0]:
            self.heap[i],self.heap[parent]=self.heap[parent],self.heap[i]
            self.heapify_up(parent)
    def heapify_down(self,i):
        smallest=i
        left=2*i+1
        right=2*i+2
        if left < len(self.heap) and self.heap[left][0] < self.heap[smallest][0]:
            smallest = left
        if right < len(self.heap) and self.heap[right][0] < self.heap[smallest][0]:
            smallest = right
        if smallest != i:
            self.heap[i], self.heap[smallest] = self.heap[smallest], self.heap[i]
            self.heapify_down(smallest)
    def is_empty(self):
        return len(self.heap) == 0
def dijkstra(graph,source):
    distances= { node: float('inf') for node in graph}
    distances[source]=0
    previous={node: None for node in graph}

    heap=MinHeap()
    heap.push((0,source))
    while not heap.is_empty():
        c_dist,c_node=heap.pop()
        if c_dist>distances[c_node]:
            continue 
        for neighbour,weight in graph[c_node]:
            distance=c_dist+weight
            if  distance<distances[neighbour]:
                distances[neighbour]=distance
                previous[neighbour]=c_node
                heap.push((distance,neighbour))
    return distances,previous
def get_path(previous,destination):
    path=[]
    current=destination
    while current is not None:
        path.append(current)
        current=previous[current]
    return list(reversed(path))
def find_nearest_driver(pickup):
    distances,_=dijkstra(graph,pickup)
    heap=MinHeap()
    for driver_id,info in drivers.items():
        if info["available"]:
            dist=distances[info["location"]]
            score = dist / info["rating"]
            heap.push((score, driver_id,dist))
    if heap.is_empty():
        return None,float('inf')
    score,driver_id,dist=heap.pop()
    return driver_id,dist
def update_traffic():
    while True:
        time.sleep(10)
        for node in graph:
            new_edges=[]
            for neighbour,weight in graph[node]:
                change=random.randint(-1,2)
                new_weight=max(1,weight+change)
                new_edges.append((neighbour,new_weight))
            graph[node]=new_edges


@app.route('/')
def home():
    return render_template('index.html')
def get_driver():
    return jsonify({
        "driver_id": "D1",
        "name": "Ravi",
        "location": "Hyderabad",
        "available": True
    })
@app.route('/shortest-path',methods=['POST'])
def shortest_path():
    data=request.get_json()
    source=data['from']
    destination=data['to']
    distances, previous=dijkstra(graph,source)
    path=get_path(previous,destination)
    cost=distances[destination]
    return jsonify({
        "from": source,
        "to": destination,
        "path":path,
        "cost": cost
    })
@app.route('/dispatch',methods=['POST'])
def dispatch():
    global active_requests
    if 'user_id' not in session:
        return jsonify({"error": "Please login first"}), 401
    data = request.get_json()
    pickup=data['pickup']
    dropoff=data['dropoff']
    driver_id,dist_to_pickup=find_nearest_driver(pickup)
    if driver_id is None:
        return jsonify({"error": "No drivers available"}), 503
    drivers[driver_id]["available"]=False
    active_requests+=1
    if active_requests <=2:
        surge=1.0
    elif active_requests<=5:
        surge=1.5
    else:
        surge=2.0
    distances,previous=dijkstra(graph,pickup)
    path=get_path(previous,dropoff)
    cost=round(distances[dropoff]*surge,2)
    cursor.execute('''
        INSERT INTO rides (driver_id, pickup, dropoff, path, cost, surge, status,user_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    ''', (driver_id, pickup, dropoff, str(path), cost, surge, 'pending',session['user_id']))
    conn.commit()
    return jsonify({
        "driver_assigned": driver_id,
        "dist_to_pickup":dist_to_pickup,
        "path":path,
        "cost":cost,
        "surge":surge,
        "active_requests":active_requests
    })
@app.route('/complete-ride',methods=['POST'])
def complete_ride():
    global active_requests
    data=request.get_json()
    driver_id=data['driver_id']
    new_location=data['location']
    if driver_id not in drivers:
        return jsonify({"error":"driver not found"}),404
    drivers[driver_id]["available"]=True
    drivers[driver_id]["location"]=new_location
    active_requests=max(0,active_requests-1)
    cursor.execute("UPDATE rides SET status = 'completed' WHERE driver_id = %s AND status = 'active'", (driver_id,))
    conn.commit()
    return jsonify({
        "message":"Ride completed",
        "driver_id": driver_id,
        "new_location":new_location,
        "available":True,
        "active_requests":active_requests
    })
@app.route('/traffic',methods=['GET'])
def get_traffic():
    return jsonify(graph)
@app.route('/cancel-ride',methods=['POST'])
def cancel_ride():
    global active_requests
    data=request.get_json()
    driver_id=data['driver_id']
    if driver_id not in drivers:
        return jsonify({"error":"Driver not found"}),404
    drivers[driver_id]['available']=True
    active_requests=max(0,active_requests-1)
    cursor.execute("UPDATE rides SET status = 'cancelled' WHERE driver_id = %s AND status = 'active'", (driver_id,))
    conn.commit()
    return jsonify({
        "message": "Ride cancelled",
        "driver_id": driver_id,
        "location": drivers[driver_id]["location"],
        "active_requests": active_requests
    })
@app.route('/ride-history', methods=['GET'])
def ride_history():
    cursor.execute('''
        SELECT ride_id, driver_id, pickup, dropoff, path, cost, surge, status, timestamp 
        FROM rides 
        WHERE user_id = %s
        ORDER BY timestamp DESC
    ''', (session['user_id'],))
    rows = cursor.fetchall()
    rides = []
    for row in rows:
        rides.append({
            "ride_id": row[0],
            "driver_id": row[1],
            "pickup": row[2],
            "dropoff": row[3],
            "path": row[4],
            "cost": float(row[5]),
            "surge": float(row[6]),
            "status": row[7],
            "timestamp": str(row[8])
        })
    return jsonify(rides)
@app.route('/book')
def book():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('book.html')
@app.route('/history')
def history():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('history.html')
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'GET':
        return render_template('signup.html')
    
    data = request.get_json()
    name = data['name']
    email = data['email']
    password = generate_password_hash(data['password'])
    role = data['role']

    try:
        cursor.execute('''
            INSERT INTO users (name, email, password, role)
            VALUES (%s, %s, %s, %s) RETURNING user_id
        ''', (name, email, password, role))
        user_id = cursor.fetchone()[0]
        
        if role == 'driver':
            driver_id = data.get('driver_id')
            cursor.execute('''
                UPDATE drivers SET user_id = %s WHERE driver_id = %s
            ''', (user_id, driver_id))
        
        conn.commit()
        return jsonify({"message": "Account created successfully!"}), 200
    except:
        conn.rollback()
        return jsonify({"message": "Email already exists!"}), 400
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        return render_template('login.html')
    
    data = request.get_json()
    email = data['email']
    password = data['password']

    cursor.execute('SELECT user_id, name, password, role FROM users WHERE email = %s', (email,))
    user = cursor.fetchone()

    if user is None:
        return jsonify({"message": "Email not found!"}), 401

    if not check_password_hash(user[2], password):
        return jsonify({"message": "Wrong password!"}), 401

    session['user_id'] = user[0]
    session['name'] = user[1]
    session['role'] = user[3]

    return jsonify({
        "message": f"Welcome {user[1]}!",
        "role": user[3]
    }), 200
@app.route('/me')
def me():
    if 'user_id' not in session:
        return jsonify({"logged_in": False})
    return jsonify({
        "logged_in": True,
        "name": session['name'],
        "role": session['role']
    })
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))
@app.route('/driver-dashboard')
def driver_dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if session['role'] != 'driver':
        return redirect(url_for('book'))
    return render_template('driver_dashboard.html')
@app.route('/driver-rides')
def driver_rides():
    if 'user_id' not in session:
        return jsonify({"error": "Please login first"}), 401
    
    cursor.execute('SELECT driver_id, rating FROM drivers WHERE user_id = %s', (session['user_id'],))
    driver = cursor.fetchone()
    
    if not driver:
        return jsonify({"error": "Driver not found"}), 404
    
    driver_id = driver[0]
    rating = float(driver[1])
    
    cursor.execute('''
        SELECT ride_id, pickup, dropoff, path, cost, status, timestamp
        FROM rides
        WHERE driver_id = %s AND status != 'pending'
        ORDER BY timestamp DESC
    ''', (driver_id,))
    rows = cursor.fetchall()
    rides = []
    total_earnings = 0
    for row in rows:
        rides.append({
            "ride_id": row[0],
            "pickup": row[1],
            "dropoff": row[2],
            "path": row[3],
            "cost": float(row[4]),
            "status": row[5],
            "timestamp": str(row[6])
        })
        if row[5] == 'completed':
            total_earnings += float(row[4])

    cursor.execute('''
        SELECT ride_id, pickup, dropoff, cost
        FROM rides
        WHERE driver_id = %s AND status = 'pending'
        ORDER BY timestamp DESC
    ''', (driver_id,))
    pending_rows = cursor.fetchall()
    pending_rides = []
    for row in pending_rows:
        pending_rides.append({
            "ride_id": row[0],
            "pickup": row[1],
            "dropoff": row[2],
            "cost": float(row[3])
        })

    return jsonify({
        "driver_id": driver_id,
        "total_rides": len(rides),
        "total_earnings": round(total_earnings, 2),
        "rating": rating,
        "rides": rides,
        "pending_rides": pending_rides
    })
@app.route('/analytics')
def analytics():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if session['role'] != 'admin':
        return redirect(url_for('book'))
    return render_template('analytics.html')

@app.route('/analytics-data')
def analytics_data():
    cursor.execute('''
        SELECT pickup, dropoff, COUNT(*) as trip_count
        FROM rides
        GROUP BY pickup, dropoff
        ORDER BY trip_count DESC
        LIMIT 5
    ''')
    busiest_routes = [{"route": f"{r[0]} → {r[1]}", "count": r[2]} for r in cursor.fetchall()]

    cursor.execute('''
        SELECT EXTRACT(HOUR FROM timestamp) as hour, COUNT(*) as count
        FROM rides
        GROUP BY hour
        ORDER BY count DESC
        LIMIT 5
    ''')
    peak_hours = [{"hour": f"{int(r[0])}:00", "count": r[1]} for r in cursor.fetchall()]

    cursor.execute('SELECT SUM(cost) FROM rides WHERE status = %s', ('completed',))
    total_earnings = cursor.fetchone()[0] or 0

    cursor.execute('SELECT COUNT(*) FROM rides')
    total_rides = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM rides WHERE status = %s', ('completed',))
    completed_rides = cursor.fetchone()[0]

    return jsonify({
        "busiest_routes": busiest_routes,
        "peak_hours": peak_hours,
        "total_earnings": float(total_earnings),
        "total_rides": total_rides,
        "completed_rides": completed_rides
    })
@app.route('/ride-status')
def ride_status():
    if 'user_id' not in session:
        return jsonify({"error": "Please login first"}), 401
    cursor.execute('''
        SELECT ride_id, driver_id, status FROM rides 
        WHERE user_id = %s 
        ORDER BY timestamp DESC 
        LIMIT 1
    ''', (session['user_id'],))
    ride = cursor.fetchone()
    if not ride:
        return jsonify({"status": "No rides yet"})
    return jsonify({
        "ride_id": ride[0],
        "driver_id": ride[1],
        "status": ride[2]
    })
@app.route('/accept-ride', methods=['POST'])
def accept_ride():
    if 'user_id' not in session:
        return jsonify({"error": "Please login first"}), 401
    
    data = request.get_json()
    ride_id = data['ride_id']
    
    cursor.execute('''
        UPDATE rides SET status = 'active' WHERE ride_id = %s
    ''', (ride_id,))
    conn.commit()
    
    return jsonify({"message": "Ride accepted!"})
if __name__ == '__main__':
    traffic_thread=threading.Thread(target=update_traffic,daemon=True)
    traffic_thread.start()
    app.run(debug=True)
    
