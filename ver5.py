import pandas as pd
import numpy as np
import random
import json
from copy import deepcopy
import os
import sys
from datetime import datetime
import matplotlib.pyplot as plt

# Cấu hình encoding cho tiếng Việt
sys.stdout.reconfigure(encoding='utf-8')

# ============================================
# CẤU HÌNH THAM SỐ
# ============================================
class Config:
    MAIN_SHIFT_VALUE = 1.0
    SUB_SHIFT_VALUE = 0.5
    MIN_SHIFTS = 5
    MAX_SHIFTS = 10
    POPULATION_SIZE = 200
    GENERATIONS = 1500
    MUTATION_RATE = 0.15
    CROSSOVER_RATE = 0.85
    ELITE_SIZE = 5
    MAX_SKILLS_PER_EMP = 4
    PENALTY_CONSECUTIVE_MAIN = 1000  # Phạt rất cao cho 2 ca chính liên tiếp

# ============================================
# 1. ĐỌC DỮ LIỆU TỪ EXCEL
# ============================================
print("=" * 70)
print("CK AI VER 2 - HỆ THỐNG XẾP LỊCH THÔNG MINH")
print("=" * 70)

# Đường dẫn folder
folder_path = r"D:\mẫu dữ liệu"
employee_file = os.path.join(folder_path, "nhan_vien.xlsx")
shift_file = os.path.join(folder_path, "ca_lam_viec.xlsx")

print(f"\n📁 Đọc file từ: {folder_path}")

# ===== ĐỌC FILE NHÂN VIÊN =====
df_emp = pd.read_excel(employee_file)
print("📋 Các cột trong file nhân viên:", list(df_emp.columns))

employees = []
for _, row in df_emp.iterrows():
    skills = []
    if pd.notna(row['Kĩ Năng 1']):
        skills.append(row['Kĩ Năng 1'])
    if pd.notna(row['Kĩ Năng 2']):
        skills.append(row['Kĩ Năng 2'])
    
    preferences = []
    if pd.notna(row['Ca ưu tiên']):
        pref_text = str(row['Ca ưu tiên']).lower().strip()
        preferences = [p.strip() for p in pref_text.split(',')]
    
    employees.append({
        'id': row['MãNV'],
        'name': row['Tên'],
        'skills': skills,
        'max_shifts': Config.MAX_SHIFTS,
        'min_shifts': Config.MIN_SHIFTS,
        'preferences': preferences,
        'original_skills': skills.copy(),
        'original_preferences': preferences.copy(),
        'current_shifts': 0,
        'performance_score': 1.0,
        'adaptability': 1.0,
        'skill_flexibility': 1.0,
        'modification_history': [],
        'main_shift_per_day': {}  # Lưu dấu hiệu đã làm ca chính trong ngày nào
    })

print(f"\n📋 Đã đọc {len(employees)} nhân viên:")
for emp in employees:
    print(f"  - {emp['id']}: {emp['name']} | Kỹ năng: {', '.join(emp['skills'])} | Ưu tiên: {emp['preferences']}")

# ===== ĐỌC FILE CA LÀM VIỆC =====
print("\n" + "=" * 70)
print("📅 ĐỌC FILE CA LÀM VIỆC...")
print("=" * 70)

df_shifts = pd.read_excel(shift_file, sheet_name='TỔNG HỢP')
shifts = []

day_order = {'Thứ 2': 0, 'Thứ 3': 1, 'Thứ 4': 2, 'Thứ 5': 3, 'Thứ 6': 4, 'Thứ 7': 5, 'Chủ nhật': 6}
time_order = {'Sáng': 0, 'Trưa': 1, 'Chiều': 2, 'Chiều tối': 3, 'Tối': 4}

for _, row in df_shifts.iterrows():
    required_skills = []
    if pd.notna(row['Kỹ năng yêu cầu']):
        required_skills = [s.strip() for s in str(row['Kỹ năng yêu cầu']).split(',')]
    
    shift_time = row['Ca']
    if 'Trưa' in shift_time or 'Chiều tối' in shift_time:
        shift_type = 'support'
    else:
        shift_type = 'main' if row['Loại ca'] == 'Chính' else 'support'
    
    time_name = shift_time.split()[0]
    time_index = time_order.get(time_name, 0)
    
    shifts.append({
        'id': row['Mã ca'],
        'day': row['Ngày'],
        'day_index': day_order.get(row['Ngày'], 0),
        'time': shift_time,
        'time_name': time_name,
        'time_index': time_index,
        'required_staff': row['Số lượng cần'],
        'required_skills': required_skills,
        'type': shift_type,
        'difficulty': 1.0
    })

# Sắp xếp ca theo ngày và thời gian
shifts.sort(key=lambda x: (x['day_index'], x['time_index']))

# Thêm thông tin về các ca liên tiếp (xuyên ngày)
for i, shift in enumerate(shifts):
    shift['consecutive_shifts'] = []
    
    # Tìm ca tiếp theo (xuyên ngày: Tối hôm trước - Sáng hôm sau)
    if i + 1 < len(shifts):
        next_shift = shifts[i + 1]
        # Kiểm tra xuyên ngày: ca hiện tại là Tối và ca sau là Sáng của ngày hôm sau
        if shift['time_name'] == 'Tối' and next_shift['time_name'] == 'Sáng' and \
           next_shift['day_index'] == shift['day_index'] + 1:
            shift['consecutive_shifts'].append({
                'shift_idx': i + 1,
                'shift': next_shift,
                'type': 'next_cross_day'
            })
    
    # Tìm ca trước đó (xuyên ngày)
    if i - 1 >= 0:
        prev_shift = shifts[i - 1]
        if prev_shift['time_name'] == 'Tối' and shift['time_name'] == 'Sáng' and \
           shift['day_index'] == prev_shift['day_index'] + 1:
            shift['consecutive_shifts'].append({
                'shift_idx': i - 1,
                'shift': prev_shift,
                'type': 'prev_cross_day'
            })

# Phân loại ca chính và ca phụ
main_shifts = [s for s in shifts if s['type'] == 'main']
support_shifts = [s for s in shifts if s['type'] == 'support']

# Tạo mapping: ca phụ đi kèm với ca chính trước và sau
for idx, s_shift in enumerate(support_shifts):
    day_shifts = [m for m in shifts if m['day'] == s_shift['day']]
    day_shifts.sort(key=lambda x: x['time_index'])
    
    current_time_idx = s_shift['time_index']
    
    # Tìm ca chính trước đó
    previous_main = None
    for m in day_shifts:
        if m['type'] == 'main' and m['time_index'] < current_time_idx:
            previous_main = m
    
    # Tìm ca chính sau đó
    next_main = None
    for m in day_shifts:
        if m['type'] == 'main' and m['time_index'] > current_time_idx:
            next_main = m
            break
    
    s_shift['previous_main'] = previous_main['id'] if previous_main else None
    s_shift['next_main'] = next_main['id'] if next_main else None

# TÍNH TOÁN ĐÚNG CÁC CHỈ SỐ
total_shifts_count = len(shifts)
total_staff_needed = sum(s['required_staff'] for s in shifts)
total_capacity = len(employees) * Config.MAX_SHIFTS

print(f"\n📊 THỐNG KÊ CA LÀM VIỆC:")
print(f"  - Tổng số ca trong tuần: {total_shifts_count} ca")
print(f"  - Ca chính (cần 2 NV): {len(main_shifts)} ca")
print(f"  - Ca phụ (cần 1 NV): {len(support_shifts)} ca")
print(f"  - Tổng nhu cầu nhân sự: {total_staff_needed} lượt ca/tuần")
print(f"  - Tổng năng lực tối đa: {total_capacity} lượt ({len(employees)} NV × {Config.MAX_SHIFTS} ca)")
print(f"  - Tỉ lệ nhu cầu/năng lực: {total_staff_needed/total_capacity*100:.1f}%")
print(f"  - ⚠️ Mỗi nhân viên chỉ được làm 1 ca chính/ngày")

# ============================================
# 2. LỚP AI THÔNG MINH
# ============================================
class SmartAI:
    def __init__(self):
        self.training_history = []
        self.adjustment_history = []
        self.performance_history = []
        
        self.current_params = {
            'mutation_rate': Config.MUTATION_RATE,
            'crossover_rate': Config.CROSSOVER_RATE,
            'weights': {
                'min_shift': 300,
                'max_shift': 200,
                'staff_count': 200,
                'skill': 100,
                'preference': 10,
                'balance': 15,
                'main_to_support': 150,
                'support_continuity': 200,
                'consecutive_main': Config.PENALTY_CONSECUTIVE_MAIN
            }
        }
        
        self.long_term_memory = {
            'best_fitness_ever': 0,
            'common_violations': {},
            'employee_patterns': {},
            'shift_patterns': {}
        }
        
        self.learning_rate = 0.05
        self.exploration_rate = 0.2
        self.load_memory()
    
    def load_memory(self):
        memory_file = os.path.join(folder_path, "ai_memory.json")
        if os.path.exists(memory_file):
            try:
                with open(memory_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.training_history = data.get('training_history', [])
                    self.adjustment_history = data.get('adjustment_history', [])
                    self.performance_history = data.get('performance_history', [])
                    saved_params = data.get('current_params', {})
                    if saved_params:
                        if 'weights' in saved_params:
                            for key in self.current_params['weights']:
                                if key not in saved_params['weights']:
                                    saved_params['weights'][key] = self.current_params['weights'][key]
                        self.current_params.update(saved_params)
                    self.long_term_memory.update(data.get('long_term_memory', {}))
                print(f"🧠 Đã tải {len(self.training_history)} kinh nghiệm")
            except Exception as e:
                print(f"⚠️ Không thể tải memory: {e}")
    
    def save_memory(self):
        memory_file = os.path.join(folder_path, "ai_memory.json")
        data = {
            'training_history': self.training_history[-200:],
            'adjustment_history': self.adjustment_history[-100:],
            'performance_history': self.performance_history[-500:],
            'current_params': self.current_params,
            'long_term_memory': self.long_term_memory,
            'last_update': datetime.now().isoformat()
        }
        with open(memory_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def observe(self, generation, fitness, shifts_per_emp, violations):
        self.training_history.append({
            'generation': generation,
            'fitness': fitness,
            'shifts_per_emp': shifts_per_emp.copy(),
            'violations': violations.copy(),
            'timestamp': datetime.now().isoformat()
        })
        self.performance_history.append(fitness)
        if fitness > self.long_term_memory['best_fitness_ever']:
            self.long_term_memory['best_fitness_ever'] = fitness
    
    def find_available_employees(self, employees, required_skills, excluded_ids=None):
        if excluded_ids is None:
            excluded_ids = []
        available = []
        for emp in employees:
            if emp['id'] in excluded_ids:
                continue
            if emp['current_shifts'] >= Config.MAX_SHIFTS:
                continue
            has_skill = any(skill in emp['skills'] for skill in required_skills)
            if has_skill:
                available.append(emp)
        available.sort(key=lambda x: (x['current_shifts'], -x['performance_score']))
        return available
    
    def modify_skill(self, employee, old_skill, new_skill):
        if old_skill in employee['skills'] and new_skill not in employee['skills']:
            idx = employee['skills'].index(old_skill)
            employee['skills'][idx] = new_skill
            employee['skill_flexibility'] *= 1.05
            employee['modification_history'].append({
                'type': 'skill_modify',
                'old': old_skill,
                'new': new_skill,
                'timestamp': datetime.now().isoformat()
            })
            return True, f"🔄 Đã chỉnh sửa kỹ năng: {old_skill} → {new_skill}"
        return False, f"Không thể chỉnh sửa"
    
    def modify_preference(self, employee, old_pref, new_pref):
        if old_pref in employee['preferences'] and new_pref not in employee['preferences']:
            idx = employee['preferences'].index(old_pref)
            employee['preferences'][idx] = new_pref
            employee['modification_history'].append({
                'type': 'preference_modify',
                'old': old_pref,
                'new': new_pref,
                'timestamp': datetime.now().isoformat()
            })
            return True, f"🔄 Đã chỉnh sửa ca ưu tiên: {old_pref} → {new_pref}"
        return False, f"Không thể chỉnh sửa"
    
    def adjust_when_exceed(self, chromosome, exceeded_emp_idx, exceeded_shift_idx):
        employees = chromosome.employees
        shifts = chromosome.shifts
        genes = chromosome.genes
        exceeded_emp = employees[exceeded_emp_idx]
        shift = shifts[exceeded_shift_idx]
        
        available_emps = self.find_available_employees(
            employees, shift['required_skills'], excluded_ids=[exceeded_emp['id']]
        )
        
        if available_emps:
            replacement = available_emps[0]
            replacement_idx = next(i for i, e in enumerate(employees) if e['id'] == replacement['id'])
            genes[exceeded_emp_idx][exceeded_shift_idx] = 0
            genes[replacement_idx][exceeded_shift_idx] = 1
            employees[exceeded_emp_idx]['current_shifts'] -= 1
            employees[replacement_idx]['current_shifts'] += 1
            
            # Cập nhật dấu hiệu ca chính trong ngày
            if shift['type'] == 'main':
                day = shift['day']
                employees[exceeded_emp_idx]['main_shift_per_day'].pop(day, None)
                employees[replacement_idx]['main_shift_per_day'][day] = shift_idx
            
            self.adjustment_history.append({
                'type': 'reassign', 'from': exceeded_emp['name'],
                'to': replacement['name'], 'shift': shift['id']
            })
            return True, f"Đã chuyển ca {shift['id']} từ {exceeded_emp['name']} sang {replacement['name']}"
        return False, f"Không tìm được người thay thế"
    
    def intelligent_modify_employee(self, chromosome, underloaded_emp_idx, shift_needs):
        emp = chromosome.employees[underloaded_emp_idx]
        adjustments = []
        
        for shift_idx, shift in enumerate(chromosome.shifts):
            staff_count = sum(chromosome.genes[:, shift_idx])
            if staff_count < shift['required_staff']:
                shortage = shift['required_staff'] - staff_count
                shift_time = shift['time_name'].lower()
                
                has_skill = any(skill in emp['skills'] for skill in shift['required_skills'])
                pref_match = shift_time in emp['preferences']
                
                if not has_skill and shortage > 0 and len(emp['skills']) < Config.MAX_SKILLS_PER_EMP:
                    missing_skills = [s for s in shift['required_skills'] if s not in emp['skills']]
                    if missing_skills and emp['skills']:
                        skill_importance = {}
                        for skill in emp['skills']:
                            count = sum(1 for s in chromosome.shifts if skill in s['required_skills'])
                            skill_importance[skill] = count
                        least_important = min(skill_importance, key=skill_importance.get)
                        success, msg = self.modify_skill(emp, least_important, missing_skills[0])
                        if success:
                            adjustments.append(msg)
                            has_skill = True
                
                if not pref_match and shortage > 0 and has_skill and emp['preferences']:
                    pref_importance = {}
                    for pref in emp['preferences']:
                        count = sum(1 for s in chromosome.shifts if s['time_name'].lower() == pref)
                        pref_importance[pref] = count
                    least_important = min(pref_importance, key=pref_importance.get)
                    success, msg = self.modify_preference(emp, least_important, shift_time)
                    if success:
                        adjustments.append(msg)
                        pref_match = True
                
                if has_skill and pref_match and emp['current_shifts'] < Config.MAX_SHIFTS:
                    # Kiểm tra nếu là ca chính thì nhân viên chưa làm ca chính trong ngày này
                    if shift['type'] == 'main':
                        if shift['day'] in emp['main_shift_per_day']:
                            continue  # Đã làm ca chính trong ngày này rồi
                    
                    chromosome.genes[underloaded_emp_idx][shift_idx] = 1
                    emp['current_shifts'] += 1
                    if shift['type'] == 'main':
                        emp['main_shift_per_day'][shift['day']] = shift_idx
                    adjustments.append(f"✅ Đã thêm ca {shift['id']} cho {emp['name']}")
                    break
        return adjustments
    
    def balance_workload(self, chromosome):
        employees = chromosome.employees
        genes = chromosome.genes
        shifts = chromosome.shifts
        adjustments = []
        
        heavy_emps = [i for i, e in enumerate(employees) if e['current_shifts'] >= 8]
        light_emps = [i for i, e in enumerate(employees) if e['current_shifts'] <= 4]
        
        for heavy_idx in heavy_emps:
            if not light_emps:
                break
            heavy_shifts = [i for i, val in enumerate(genes[heavy_idx]) if val == 1]
            for shift_idx in heavy_shifts:
                shift = shifts[shift_idx]
                for light_idx in light_emps:
                    light_emp = employees[light_idx]
                    has_skill = any(skill in light_emp['skills'] for skill in shift['required_skills'])
                    
                    # Kiểm tra nếu là ca chính thì người nhận chưa làm ca chính trong ngày đó
                    if shift['type'] == 'main':
                        if shift['day'] in light_emp['main_shift_per_day']:
                            continue
                    
                    if has_skill and light_emp['current_shifts'] < Config.MAX_SHIFTS:
                        genes[heavy_idx][shift_idx] = 0
                        genes[light_idx][shift_idx] = 1
                        employees[heavy_idx]['current_shifts'] -= 1
                        employees[light_idx]['current_shifts'] += 1
                        
                        # Cập nhật dấu hiệu ca chính
                        if shift['type'] == 'main':
                            employees[heavy_idx]['main_shift_per_day'].pop(shift['day'], None)
                            employees[light_idx]['main_shift_per_day'][shift['day']] = shift_idx
                        
                        adjustments.append(f"⚖️ Cân bằng: {employees[heavy_idx]['name']} → {light_emp['name']} ca {shift['id']}")
                        if employees[heavy_idx]['current_shifts'] < 8:
                            heavy_emps.remove(heavy_idx)
                        if employees[light_idx]['current_shifts'] > 4:
                            light_emps.remove(light_idx)
                        break
                if not heavy_emps or not light_emps:
                    break
        return adjustments
    
    def ensure_support_shift_continuity(self, chromosome):
        employees = chromosome.employees
        shifts = chromosome.shifts
        genes = chromosome.genes
        adjustments = []
        
        for s_idx, shift in enumerate(shifts):
            if shift['type'] == 'support':
                valid_workers = set()
                if shift.get('previous_main'):
                    prev_main_idx = next((i for i, s in enumerate(shifts) if s['id'] == shift['previous_main']), None)
                    if prev_main_idx is not None:
                        prev_workers = [i for i in range(len(employees)) if genes[i][prev_main_idx] == 1]
                        valid_workers.update(prev_workers)
                if shift.get('next_main'):
                    next_main_idx = next((i for i, s in enumerate(shifts) if s['id'] == shift['next_main']), None)
                    if next_main_idx is not None:
                        next_workers = [i for i in range(len(employees)) if genes[i][next_main_idx] == 1]
                        valid_workers.update(next_workers)
                
                support_workers = [i for i in range(len(employees)) if genes[i][s_idx] == 1]
                for sw in support_workers:
                    if sw not in valid_workers and valid_workers:
                        replacement = next(iter(valid_workers))
                        replacement_emp = employees[replacement]
                        if (replacement_emp['current_shifts'] < Config.MAX_SHIFTS and
                            any(skill in replacement_emp['skills'] for skill in shift['required_skills'])):
                            genes[sw][s_idx] = 0
                            genes[replacement][s_idx] = 1
                            employees[sw]['current_shifts'] -= 1
                            employees[replacement]['current_shifts'] += 1
                            adjustments.append(f"🔄 Ca phụ {shift['id']}: {employees[sw]['name']} → {replacement_emp['name']}")
        return adjustments
    
    def analyze_and_adjust(self, generation, fitness, shifts_per_emp, no_improvement_count):
        adjustments = []
        if len(self.performance_history) > 20:
            recent = self.performance_history[-20:]
            old = self.performance_history[-40:-20] if len(self.performance_history) > 40 else recent
            recent_avg = np.mean(recent)
            old_avg = np.mean(old)
            improvement_rate = (recent_avg - old_avg) / max(old_avg, 1)
            if improvement_rate < 0.01:
                self.current_params['mutation_rate'] = min(0.3, self.current_params['mutation_rate'] * 1.2)
                adjustments.append(f"📈 Tăng đột biến: {self.current_params['mutation_rate']:.2%}")
        
        under_5 = sum(1 for s in shifts_per_emp if s < Config.MIN_SHIFTS)
        over_10 = sum(1 for s in shifts_per_emp if s > Config.MAX_SHIFTS)
        
        if under_5 > 0 and no_improvement_count > 50:
            old_weight = self.current_params['weights']['min_shift']
            self.current_params['weights']['min_shift'] = min(500, old_weight * 1.2)
            adjustments.append(f"⚖️ Tăng phạt thiếu ca: {old_weight:.0f}→{self.current_params['weights']['min_shift']:.0f}")
        
        if over_10 > 0 and no_improvement_count > 30:
            old_weight = self.current_params['weights']['max_shift']
            self.current_params['weights']['max_shift'] = min(400, old_weight * 1.15)
            adjustments.append(f"⚖️ Tăng phạt vượt ca: {old_weight:.0f}→{self.current_params['weights']['max_shift']:.0f}")
        
        if no_improvement_count > 100:
            self.exploration_rate = min(0.4, self.exploration_rate * 1.2)
            adjustments.append(f"🔍 Tăng khám phá: {self.exploration_rate:.2%}")
        elif no_improvement_count < 20 and fitness > 900:
            self.exploration_rate = max(0.1, self.exploration_rate * 0.9)
        return adjustments

# ============================================
# 3. LỚP CHROMOSOME
# ============================================
class ScheduleChromosome:
    def __init__(self, employees, shifts, ai=None):
        self.employees = employees
        self.shifts = shifts
        self.ai = ai
        self.genes = np.zeros((len(employees), len(shifts)), dtype=int)
        self.fitness = 0
        self.details = {}
        self.shift_values = {}
    
    def random_initialize(self):
        """Khởi tạo với ràng buộc: 1 nhân viên chỉ làm 1 ca chính/ngày"""
        
        # Reset
        for emp in self.employees:
            emp['current_shifts'] = 0
            emp['main_shift_per_day'] = {}
        
        for shift_idx, shift in enumerate(self.shifts):
            required = shift['required_staff']
            
            # Tìm nhân viên phù hợp
            suitable = []
            for emp_idx, emp in enumerate(self.employees):
                if emp['current_shifts'] >= Config.MAX_SHIFTS:
                    continue
                
                # Nếu là ca chính, kiểm tra đã làm ca chính trong ngày chưa
                if shift['type'] == 'main':
                    if shift['day'] in emp['main_shift_per_day']:
                        continue
                
                # Kiểm tra kỹ năng
                has_skill = any(skill in emp['skills'] for skill in shift['required_skills'])
                if has_skill:
                    suitable.append(emp_idx)
            
            if len(suitable) < required:
                # Mở rộng tìm kiếm: bỏ qua kiểm tra ca chính/ngày
                suitable = []
                for emp_idx, emp in enumerate(self.employees):
                    if emp['current_shifts'] < Config.MAX_SHIFTS:
                        has_skill = any(skill in emp['skills'] for skill in shift['required_skills'])
                        if has_skill:
                            suitable.append(emp_idx)
            
            if suitable:
                suitable.sort(key=lambda x: self.employees[x]['current_shifts'])
                
                # Nếu là ca phụ, ưu tiên người đã làm ca chính trước/sau
                if shift['type'] == 'support':
                    valid_workers = set()
                    if shift.get('previous_main'):
                        prev_main_idx = next((i for i, s in enumerate(self.shifts) if s['id'] == shift['previous_main']), None)
                        if prev_main_idx is not None:
                            prev_workers = [i for i in range(len(self.employees)) if self.genes[i][prev_main_idx] == 1]
                            valid_workers.update(prev_workers)
                    if shift.get('next_main'):
                        next_main_idx = next((i for i, s in enumerate(self.shifts) if s['id'] == shift['next_main']), None)
                        if next_main_idx is not None:
                            next_workers = [i for i in range(len(self.employees)) if self.genes[i][next_main_idx] == 1]
                            valid_workers.update(next_workers)
                    
                    if valid_workers:
                        suitable = [w for w in suitable if w in valid_workers] + [w for w in suitable if w not in valid_workers]
                
                selected = random.sample(suitable[:max(required*2, len(suitable))], 
                                        min(required, len(suitable)))
                
                for emp_idx in selected:
                    self.genes[emp_idx][shift_idx] = 1
                    self.employees[emp_idx]['current_shifts'] += 1
                    if shift['type'] == 'main':
                        self.employees[emp_idx]['main_shift_per_day'][shift['day']] = shift_idx
            
            self.shift_values[shift['id']] = 1.0 if shift['type'] == 'main' else 0.5
    
    def swap_shifts_between_days(self):
        """Đảo ca giữa các ngày (chỉ đảo nhân viên giữa 2 ca cùng loại)"""
        days = list(set([s['day'] for s in self.shifts]))
        if len(days) < 2:
            return False
        
        day1, day2 = random.sample(days, 2)
        
        # Lấy ca chính của 2 ngày
        main_shifts_day1 = [(i, s) for i, s in enumerate(self.shifts) if s['day'] == day1 and s['type'] == 'main']
        main_shifts_day2 = [(i, s) for i, s in enumerate(self.shifts) if s['day'] == day2 and s['type'] == 'main']
        
        # Ưu tiên đảo ca chính trước
        if main_shifts_day1 and main_shifts_day2:
            idx1, shift1 = random.choice(main_shifts_day1)
            idx2, shift2 = random.choice(main_shifts_day2)
        else:
            # Nếu không có ca chính, đảo ca phụ
            support_shifts_day1 = [(i, s) for i, s in enumerate(self.shifts) if s['day'] == day1 and s['type'] == 'support']
            support_shifts_day2 = [(i, s) for i, s in enumerate(self.shifts) if s['day'] == day2 and s['type'] == 'support']
            if not support_shifts_day1 or not support_shifts_day2:
                return False
            idx1, shift1 = random.choice(support_shifts_day1)
            idx2, shift2 = random.choice(support_shifts_day2)
        
        # Lấy danh sách nhân viên
        workers1 = [i for i in range(len(self.employees)) if self.genes[i][idx1] == 1]
        workers2 = [i for i in range(len(self.employees)) if self.genes[i][idx2] == 1]
        
        if not workers1 or not workers2:
            return False
        
        # Đảo 1 nhân viên
        w1 = random.choice(workers1)
        w2 = random.choice(workers2)
        
        # Kiểm tra kỹ năng và ràng buộc ca chính/ngày
        can_swap1 = any(skill in self.employees[w2]['skills'] for skill in shift1['required_skills'])
        can_swap2 = any(skill in self.employees[w1]['skills'] for skill in shift2['required_skills'])
        
        # Kiểm tra ràng buộc ca chính/ngày
        if shift1['type'] == 'main':
            if shift1['day'] in self.employees[w2]['main_shift_per_day']:
                can_swap1 = False
        if shift2['type'] == 'main':
            if shift2['day'] in self.employees[w1]['main_shift_per_day']:
                can_swap2 = False
        
        if can_swap1 and can_swap2:
            # Thực hiện đảo
            self.genes[w1][idx1] = 0
            self.genes[w2][idx1] = 1
            self.genes[w2][idx2] = 0
            self.genes[w1][idx2] = 1
            
            # Cập nhật dấu hiệu ca chính
            if shift1['type'] == 'main':
                self.employees[w1]['main_shift_per_day'].pop(shift1['day'], None)
                self.employees[w2]['main_shift_per_day'][shift1['day']] = idx1
            if shift2['type'] == 'main':
                self.employees[w2]['main_shift_per_day'].pop(shift2['day'], None)
                self.employees[w1]['main_shift_per_day'][shift2['day']] = idx2
            
            return True
        return False
    
    def copy(self):
        new = ScheduleChromosome(self.employees, self.shifts, self.ai)
        new.genes = self.genes.copy()
        new.fitness = self.fitness
        new.details = self.details.copy()
        new.shift_values = self.shift_values.copy()
        # Copy main_shift_per_day
        for emp, new_emp in zip(self.employees, new.employees):
            new_emp['main_shift_per_day'] = emp['main_shift_per_day'].copy()
        return new

# ============================================
# 4. HÀM ĐÁNH GIÁ
# ============================================
def calculate_fitness(chromosome, weights=None):
    if weights is None:
        weights = {
            'min_shift': 300, 'max_shift': 200, 'staff_count': 200,
            'skill': 100, 'preference': 10, 'balance': 15,
            'main_to_support': 150, 'support_continuity': 200,
            'consecutive_main': Config.PENALTY_CONSECUTIVE_MAIN
        }
    
    total_score = 1000
    penalty = 0
    violations = []
    
    # Reset
    for emp in chromosome.employees:
        emp['current_shifts'] = 0
        emp['main_shift_per_day'] = {}
    
    # Ràng buộc 1: Đủ số lượng và cập nhật dấu hiệu ca chính
    for shift_idx, shift in enumerate(chromosome.shifts):
        staff_count = 0
        for emp_idx in range(len(chromosome.employees)):
            if chromosome.genes[emp_idx][shift_idx] == 1:
                staff_count += 1
                chromosome.employees[emp_idx]['current_shifts'] += 1
                if shift['type'] == 'main':
                    chromosome.employees[emp_idx]['main_shift_per_day'][shift['day']] = shift_idx
        
        required = shift['required_staff']
        if staff_count < required:
            penalty += (required - staff_count) * weights['staff_count']
            violations.append(f"Thiếu {required-staff_count} NV ca {shift['id']}")
        elif staff_count > required:
            penalty += (staff_count - required) * 50
    
    # Ràng buộc 2: Tối thiểu 5 ca
    for emp in chromosome.employees:
        if emp['current_shifts'] < emp['min_shifts']:
            shortage = emp['min_shifts'] - emp['current_shifts']
            penalty += shortage * weights['min_shift']
            violations.append(f"{emp['name']} chỉ có {emp['current_shifts']}/{emp['min_shifts']} ca")
        if emp['current_shifts'] > Config.MAX_SHIFTS:
            excess = emp['current_shifts'] - Config.MAX_SHIFTS
            penalty += excess * weights['max_shift'] * 2
            violations.append(f"{emp['name']} vượt {excess} ca")
    
    # Ràng buộc 3: Kỹ năng phù hợp
    for shift_idx, shift in enumerate(chromosome.shifts):
        for emp_idx, emp in enumerate(chromosome.employees):
            if chromosome.genes[emp_idx][shift_idx] == 1:
                has_skill = any(skill in emp['skills'] for skill in shift['required_skills'])
                if not has_skill:
                    penalty += weights['skill']
                    violations.append(f"{emp['name']} thiếu kỹ năng ca {shift['id']}")
    
    # Ràng buộc 4: Mỗi nhân viên chỉ được làm 1 ca chính/ngày
    for emp in chromosome.employees:
        # Kiểm tra nếu có nhiều hơn 1 ca chính trong cùng ngày
        main_shifts_per_day = {}
        for shift_idx in emp['main_shift_per_day'].values():
            shift = chromosome.shifts[shift_idx]
            day = shift['day']
            if day in main_shifts_per_day:
                penalty += weights['consecutive_main'] * 2
                violations.append(f"{emp['name']} làm 2 ca chính trong ngày {day}")
            else:
                main_shifts_per_day[day] = shift_idx
    
    # Ràng buộc 5: KHÔNG 2 ca chính liên tiếp xuyên ngày (Tối -> Sáng)
    for emp in chromosome.employees:
        # Lấy danh sách ca chính theo ngày
        main_shifts_by_day = {}
        for day, shift_idx in emp['main_shift_per_day'].items():
            shift = chromosome.shifts[shift_idx]
            main_shifts_by_day[shift['day_index']] = (shift['time_name'], shift_idx)
        
        # Kiểm tra xuyên ngày: Tối hôm trước và Sáng hôm sau
        for day_idx in range(6):
            if day_idx in main_shifts_by_day and (day_idx + 1) in main_shifts_by_day:
                time1, shift_idx1 = main_shifts_by_day[day_idx]
                time2, shift_idx2 = main_shifts_by_day[day_idx + 1]
                if time1 == 'Tối' and time2 == 'Sáng':
                    penalty += weights['consecutive_main']
                    shift1 = chromosome.shifts[shift_idx1]
                    shift2 = chromosome.shifts[shift_idx2]
                    violations.append(f"{emp['name']} làm 2 ca chính liên tiếp xuyên ngày: {shift1['id']} và {shift2['id']}")
    
    # Ràng buộc 6: Tôn trọng ca ưu tiên
    for emp_idx, emp in enumerate(chromosome.employees):
        if not emp['preferences']:
            continue
        emp_prefs = [p.lower().strip() for p in emp['preferences']]
        for shift_idx, shift in enumerate(chromosome.shifts):
            if chromosome.genes[emp_idx][shift_idx] == 1:
                shift_time = shift['time_name'].lower()
                if shift_time not in emp_prefs:
                    penalty += weights['preference']
    
    # Ràng buộc 7: Cân bằng số ca
    shifts_per_emp = [emp['current_shifts'] for emp in chromosome.employees]
    avg_shifts = np.mean(shifts_per_emp)
    for shifts in shifts_per_emp:
        if abs(shifts - avg_shifts) > 2:
            penalty += abs(shifts - avg_shifts) * weights['balance']
    
    # Ràng buộc 8: Ca phụ bắt buộc phải là người làm ca chính trước hoặc sau
    for s_idx, shift in enumerate(chromosome.shifts):
        if shift['type'] == 'support':
            valid_workers = set()
            if shift.get('previous_main'):
                prev_main_idx = next((i for i, s in enumerate(chromosome.shifts) if s['id'] == shift['previous_main']), None)
                if prev_main_idx is not None:
                    prev_workers = [i for i in range(len(chromosome.employees)) if chromosome.genes[i][prev_main_idx] == 1]
                    valid_workers.update(prev_workers)
            if shift.get('next_main'):
                next_main_idx = next((i for i, s in enumerate(chromosome.shifts) if s['id'] == shift['next_main']), None)
                if next_main_idx is not None:
                    next_workers = [i for i in range(len(chromosome.employees)) if chromosome.genes[i][next_main_idx] == 1]
                    valid_workers.update(next_workers)
            support_workers = [i for i in range(len(chromosome.employees)) if chromosome.genes[i][s_idx] == 1]
            for sw in support_workers:
                if valid_workers and sw not in valid_workers:
                    penalty += weights['support_continuity']
                    violations.append(f"Ca phụ {shift['id']}: {chromosome.employees[sw]['name']} không làm ca chính trước/sau")
    
    chromosome.fitness = max(0, total_score - penalty)
    chromosome.details = {
        'score': chromosome.fitness,
        'penalty': penalty,
        'shifts_per_emp': shifts_per_emp,
        'avg': avg_shifts,
        'violations': violations[:5]
    }
    return chromosome.fitness

# ============================================
# 5. CÁC TOÁN TỬ DI TRUYỀN
# ============================================
def selection(population, num_parents, tournament_size=3):
    parents = []
    for _ in range(num_parents):
        tournament = random.sample(population, min(tournament_size, len(population)))
        best = max(tournament, key=lambda x: x.fitness)
        parents.append(best.copy())
    return parents

def crossover(parent1, parent2):
    child = parent1.copy()
    num_shifts = len(parent1.shifts)
    point1 = random.randint(0, num_shifts // 3)
    point2 = random.randint(num_shifts // 2, num_shifts - 1)
    for emp_idx in range(len(child.employees)):
        for shift_idx in range(point1, point2):
            child.genes[emp_idx][shift_idx] = parent2.genes[emp_idx][shift_idx]
    return child

def mutation(chromosome, mutation_rate=0.15, ai=None):
    num_employees = len(chromosome.employees)
    num_shifts = len(chromosome.shifts)
    
    # 50% đảo ca giữa các ngày
    if random.random() < 0.5:
        chromosome.swap_shifts_between_days()
    
    # 50% đột biến ngẫu nhiên
    for emp_idx in range(num_employees):
        for shift_idx in range(num_shifts):
            if random.random() < mutation_rate:
                chromosome.genes[emp_idx][shift_idx] = 1 - chromosome.genes[emp_idx][shift_idx]
    
    # Sửa lỗi: đảm bảo mỗi ca có đủ nhân viên và không vi phạm 1 ca chính/ngày
    for shift_idx, shift in enumerate(chromosome.shifts):
        required = shift['required_staff']
        staff_count = sum(chromosome.genes[:, shift_idx])
        
        if staff_count < required:
            available = []
            for emp_idx in range(num_employees):
                if (chromosome.genes[emp_idx][shift_idx] == 0 and 
                    chromosome.employees[emp_idx]['current_shifts'] < Config.MAX_SHIFTS):
                    
                    has_skill = any(skill in chromosome.employees[emp_idx]['skills'] for skill in shift['required_skills'])
                    if has_skill:
                        # Nếu là ca chính, kiểm tra chưa làm ca chính trong ngày
                        if shift['type'] == 'main':
                            if shift['day'] in chromosome.employees[emp_idx]['main_shift_per_day']:
                                continue
                        available.append(emp_idx)
            
            if available:
                to_add = random.sample(available, min(required - staff_count, len(available)))
                for emp_idx in to_add:
                    chromosome.genes[emp_idx][shift_idx] = 1
                    chromosome.employees[emp_idx]['current_shifts'] += 1
                    if shift['type'] == 'main':
                        chromosome.employees[emp_idx]['main_shift_per_day'][shift['day']] = shift_idx
    
    return chromosome

# ============================================
# 6. THUẬT TOÁN DI TRUYỀN CHÍNH
# ============================================
def genetic_algorithm(employees, shifts, population_size=200, generations=1500,
                      mutation_rate=0.15, crossover_rate=0.85, elite_size=5):
    
    print("\n" + "=" * 70)
    print("🚀 BẮT ĐẦU THUẬT TOÁN DI TRUYỀN VỚI AI THÔNG MINH...")
    print("=" * 70)
    
    ai = SmartAI()
    
    print(f"\n📊 THAM SỐ:")
    print(f"  - Số nhân viên: {len(employees)}")
    print(f"  - Số ca làm: {len(shifts)} ca")
    print(f"  - Tổng nhu cầu: {total_staff_needed} lượt")
    print(f"  - Giới hạn tối đa: {Config.MAX_SHIFTS} ca/NV")
    print(f"  - ⚠️ Mỗi nhân viên chỉ được làm 1 ca chính/ngày")
    print(f"  - ✅ CHO PHÉP: ca chính + ca phụ liên tiếp")
    print(f"  - 🔄 Có thể đảo ca giữa các ngày")
    
    population = []
    for i in range(population_size):
        emp_copy = deepcopy(employees)
        chromosome = ScheduleChromosome(emp_copy, shifts, ai)
        chromosome.random_initialize()
        calculate_fitness(chromosome, ai.current_params['weights'])
        population.append(chromosome)
    
    best_chromosome = None
    best_fitness = -float('inf')
    no_improvement = 0
    fitness_history = []
    
    print("\n" + "=" * 70)
    print("📈 TIẾN TRÌNH TIẾN HÓA")
    print("=" * 70)
    
    for generation in range(generations):
        for chromosome in population:
            calculate_fitness(chromosome, ai.current_params['weights'])
        
        population.sort(key=lambda x: x.fitness, reverse=True)
        current_best = population[0]
        
        if current_best.fitness > best_fitness:
            best_fitness = current_best.fitness
            best_chromosome = current_best.copy()
            no_improvement = 0
        else:
            no_improvement += 1
        
        fitness_history.append(best_fitness)
        
        if generation % 10 == 0:
            shifts_per_emp = current_best.details['shifts_per_emp']
            violations = current_best.details.get('violations', [])
            
            ai.observe(generation, best_fitness, shifts_per_emp, violations)
            param_adjustments = ai.analyze_and_adjust(generation, best_fitness, shifts_per_emp, no_improvement)
            balance_adjustments = ai.balance_workload(current_best)
            support_adjustments = ai.ensure_support_shift_continuity(current_best)
            
            over_10 = sum(1 for s in shifts_per_emp if s > Config.MAX_SHIFTS)
            if over_10 > 0:
                for i, shifts_count in enumerate(shifts_per_emp):
                    if shifts_count > Config.MAX_SHIFTS:
                        emp_shifts = [j for j, val in enumerate(current_best.genes[i]) if val == 1]
                        for shift_idx in emp_shifts:
                            success, msg = ai.adjust_when_exceed(current_best, i, shift_idx)
                            if success:
                                print(f"   ├─ ✓ {msg}")
                                break
            
            under_5 = sum(1 for s in shifts_per_emp if s < Config.MIN_SHIFTS)
            if under_5 > 0:
                shift_needs = {}
                for shift_idx, shift in enumerate(current_best.shifts):
                    staff_count = sum(current_best.genes[:, shift_idx])
                    if staff_count < shift['required_staff']:
                        shift_time = shift['time_name'].lower()
                        shift_needs[shift_time] = shift_needs.get(shift_time, 0) + (shift['required_staff'] - staff_count)
                
                for i, shifts_count in enumerate(shifts_per_emp):
                    if shifts_count < Config.MIN_SHIFTS:
                        ai_adjustments = ai.intelligent_modify_employee(current_best, i, shift_needs)
                        if ai_adjustments:
                            for adj in ai_adjustments:
                                if "✅" in adj or "🔄" in adj:
                                    print(f"   ├─ {adj}")
            
            total_assigned = sum(shifts_per_emp)
            consecutive_main_violations = sum(1 for v in violations if "2 ca chính" in v or "liên tiếp" in v)
            
            print(f"\n📊 THẾ HỆ {generation}:")
            print(f"   ├─ Fitness: {best_fitness:6.0f} (best: {ai.long_term_memory['best_fitness_ever']:.0f})")
            print(f"   ├─ TB: {np.mean([c.fitness for c in population]):6.0f}")
            print(f"   ├─ Đã xếp: {total_assigned}/{total_staff_needed} lượt ({total_assigned/total_staff_needed*100:.1f}%)")
            print(f"   ├─ Dưới {Config.MIN_SHIFTS}: {under_5} | Trên {Config.MAX_SHIFTS}: {over_10}")
            print(f"   ├─ Vi phạm ca chính: {consecutive_main_violations}")
            
            if param_adjustments:
                for adj in param_adjustments[:2]:
                    print(f"   ├─ {adj}")
            if balance_adjustments:
                for adj in balance_adjustments[:2]:
                    print(f"   ├─ {adj}")
            if support_adjustments:
                for adj in support_adjustments[:2]:
                    print(f"   ├─ {adj}")
            if violations:
                print(f"   └─ ⚠️ {violations[0]}")
        
        if best_fitness >= 990:
            print(f"\n✅ ĐẠT FITNESS TỐI ĐA ở thế hệ {generation}!")
            break
        
        if no_improvement > 300:
            print(f"\n⏹️ Dừng sớm ở thế hệ {generation}")
            break
        
        new_population = []
        for i in range(elite_size):
            new_population.append(population[i].copy())
        
        parents = selection(population, population_size // 2)
        
        while len(new_population) < population_size:
            parent1 = random.choice(parents)
            parent2 = random.choice(parents)
            if random.random() < crossover_rate:
                child = crossover(parent1, parent2)
            else:
                child = parent1.copy()
            child = mutation(child, ai.current_params['mutation_rate'], ai)
            calculate_fitness(child, ai.current_params['weights'])
            new_population.append(child)
        
        population = new_population
    
    plt.figure(figsize=(12, 5))
    plt.subplot(1, 2, 1)
    plt.plot(fitness_history)
    plt.title('Fitness Evolution')
    plt.xlabel('Generation')
    plt.ylabel('Fitness')
    plt.grid(True)
    plt.subplot(1, 2, 2)
    if ai.performance_history:
        plt.plot(ai.performance_history)
        plt.title('AI Learning Progress')
        plt.xlabel('Observation')
        plt.ylabel('Fitness')
        plt.grid(True)
    plt.tight_layout()
    plt.savefig(os.path.join(folder_path, 'evolution_chart.png'))
    plt.show()
    
    ai.save_memory()
    return best_chromosome, ai

# ============================================
# 7. HÀM SỬA LỖI SAU KHI CHẠY
# ============================================
def fix_violations(chromosome, ai):
    """Sửa các vi phạm sau khi chạy"""
    employees = chromosome.employees
    shifts = chromosome.shifts
    genes = chromosome.genes
    fixes = []
    
    # Sửa vi phạm: 2 ca chính trong cùng ngày
    for emp_idx, emp in enumerate(employees):
        main_shifts_in_day = {}
        for shift_idx, val in enumerate(genes[emp_idx]):
            if val == 1 and shifts[shift_idx]['type'] == 'main':
                day = shifts[shift_idx]['day']
                if day in main_shifts_in_day:
                    # Phát hiện vi phạm, bỏ ca sau
                    shift_to_remove = shift_idx
                    shift_to_fix = shifts[shift_to_remove]
                    
                    # Tìm người thay thế
                    available = []
                    for other_idx, other_emp in enumerate(employees):
                        if other_idx != emp_idx and genes[other_idx][shift_to_remove] == 0:
                            if other_emp['current_shifts'] < Config.MAX_SHIFTS:
                                has_skill = any(s in other_emp['skills'] for s in shift_to_fix['required_skills'])
                                if has_skill:
                                    # Kiểm tra người nhận chưa có ca chính trong ngày này
                                    if shift_to_fix['type'] == 'main':
                                        if shift_to_fix['day'] in other_emp['main_shift_per_day']:
                                            continue
                                    available.append(other_idx)
                    
                    if available:
                        replacement = min(available, key=lambda x: employees[x]['current_shifts'])
                        genes[emp_idx][shift_to_remove] = 0
                        genes[replacement][shift_to_remove] = 1
                        employees[emp_idx]['current_shifts'] -= 1
                        employees[replacement]['current_shifts'] += 1
                        if shift_to_fix['type'] == 'main':
                            employees[emp_idx]['main_shift_per_day'].pop(shift_to_fix['day'], None)
                            employees[replacement]['main_shift_per_day'][shift_to_fix['day']] = shift_to_remove
                        fixes.append(f"🔧 Sửa vi phạm 2 ca chính cùng ngày: {emp['name']} bỏ ca {shift_to_fix['id']}, chuyển cho {employees[replacement]['name']}")
                else:
                    main_shifts_in_day[day] = shift_idx
    
    # Sửa vi phạm: 2 ca chính liên tiếp xuyên ngày
    for emp_idx, emp in enumerate(employees):
        # Lấy danh sách ca chính theo ngày
        main_by_day = {}
        for shift_idx, val in enumerate(genes[emp_idx]):
            if val == 1 and shifts[shift_idx]['type'] == 'main':
                day_idx = shifts[shift_idx]['day_index']
                main_by_day[day_idx] = (shifts[shift_idx]['time_name'], shift_idx)
        
        for day_idx in range(6):
            if day_idx in main_by_day and (day_idx + 1) in main_by_day:
                time1, shift_idx1 = main_by_day[day_idx]
                time2, shift_idx2 = main_by_day[day_idx + 1]
                if time1 == 'Tối' and time2 == 'Sáng':
                    # Bỏ ca sáng hôm sau
                    shift_to_remove = shift_idx2
                    shift_to_fix = shifts[shift_to_remove]
                    
                    available = []
                    for other_idx, other_emp in enumerate(employees):
                        if other_idx != emp_idx and genes[other_idx][shift_to_remove] == 0:
                            if other_emp['current_shifts'] < Config.MAX_SHIFTS:
                                has_skill = any(s in other_emp['skills'] for s in shift_to_fix['required_skills'])
                                if has_skill:
                                    if shift_to_fix['day'] not in other_emp['main_shift_per_day']:
                                        available.append(other_idx)
                    
                    if available:
                        replacement = min(available, key=lambda x: employees[x]['current_shifts'])
                        genes[emp_idx][shift_to_remove] = 0
                        genes[replacement][shift_to_remove] = 1
                        employees[emp_idx]['current_shifts'] -= 1
                        employees[replacement]['current_shifts'] += 1
                        employees[emp_idx]['main_shift_per_day'].pop(shift_to_fix['day'], None)
                        employees[replacement]['main_shift_per_day'][shift_to_fix['day']] = shift_to_remove
                        fixes.append(f"🔧 Sửa vi phạm 2 ca chính xuyên ngày: {emp['name']} bỏ ca {shift_to_fix['id']}, chuyển cho {employees[replacement]['name']}")
    
    return fixes

def final_fix_schedule(chromosome, ai):
    """Hàm tổng hợp sửa lỗi"""
    print("\n" + "=" * 70)
    print("🔧 AI ĐANG TIẾN HÀNH SỬA LỖI CUỐI CÙNG...")
    print("=" * 70)
    
    all_fixes = fix_violations(chromosome, ai)
    
    for fix in all_fixes:
        print(f"  {fix}")
    
    print(f"\n✅ ĐÃ HOÀN TẤT SỬA LỖI! Tổng số lần chỉnh sửa: {len(all_fixes)}")
    return all_fixes

# ============================================
# 8. XUẤT KẾT QUẢ
# ============================================
def export_schedule(chromosome, ai, output_file):
    employees = chromosome.employees
    shifts = chromosome.shifts
    genes = chromosome.genes
    
    days = ['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'Chủ nhật']
    total_staff_needed = sum(s['required_staff'] for s in shifts)
    total_staff_assigned = int(np.sum(genes))
    
    with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
        all_data = []
        for day in days:
            day_shifts = [(i, s) for i, s in enumerate(shifts) if s['day'] == day]
            for shift_idx, shift in day_shifts:
                assigned = []
                for emp_idx, emp in enumerate(employees):
                    if genes[emp_idx][shift_idx] == 1:
                        assigned.append(emp['name'])
                all_data.append({
                    'Ngày': day, 'Mã ca': shift['id'], 'Ca': shift['time'],
                    'Loại ca': 'Chính' if shift['type'] == 'main' else 'Phụ',
                    'Số cần': shift['required_staff'], 'Số thực': len(assigned),
                    'Nhân viên': ', '.join(assigned) if assigned else ''
                })
        pd.DataFrame(all_data).to_excel(writer, sheet_name='TỔNG HỢP LỊCH', index=False)
        
        emp_data = []
        for emp in employees:
            status = "✅ OK"
            if emp['current_shifts'] < Config.MIN_SHIFTS:
                status = f"❌ THIẾU {Config.MIN_SHIFTS-emp['current_shifts']}"
            elif emp['current_shifts'] > Config.MAX_SHIFTS:
                status = f"❌ VƯỢT {emp['current_shifts']-Config.MAX_SHIFTS}"
            
            skills_goc = ', '.join(emp['original_skills'])
            skills_hien_tai = ', '.join(emp['skills'])
            if emp['skills'] != emp['original_skills']:
                skills_hien_tai += " 🔄"
            
            prefs_goc = ', '.join(emp['original_preferences']) if emp['original_preferences'] else 'Không'
            prefs_hien_tai = ', '.join(emp['preferences']) if emp['preferences'] else 'Không'
            if emp['preferences'] != emp['original_preferences']:
                prefs_hien_tai += " 🔄"
            
            emp_data.append({
                'Mã NV': emp['id'], 'Tên NV': emp['name'],
                'Kỹ năng (gốc)': skills_goc, 'Kỹ năng (sau AI)': skills_hien_tai,
                'Số ca': emp['current_shifts'], 'Trạng thái': status,
                'Ca ưu tiên (gốc)': prefs_goc, 'Ca ưu tiên (sau AI)': prefs_hien_tai,
                'Số ngày có ca chính': len(emp['main_shift_per_day'])
            })
        pd.DataFrame(emp_data).to_excel(writer, sheet_name='NHÂN VIÊN', index=False)
        
        stats_data = [
            {'Chỉ tiêu': 'TỔNG SỐ CA', 'Giá trị': len(shifts)},
            {'Chỉ tiêu': 'TỔNG NHU CẦU', 'Giá trị': total_staff_needed},
            {'Chỉ tiêu': 'ĐÃ XẾP', 'Giá trị': total_staff_assigned},
            {'Chỉ tiêu': 'TỈ LỆ', 'Giá trị': f"{total_staff_assigned/total_staff_needed*100:.1f}%"},
            {'Chỉ tiêu': 'NV ĐỦ CA', 'Giá trị': sum(1 for e in employees if e['current_shifts'] >= Config.MIN_SHIFTS)},
            {'Chỉ tiêu': 'NV THIẾU CA', 'Giá trị': sum(1 for e in employees if e['current_shifts'] < Config.MIN_SHIFTS)},
            {'Chỉ tiêu': 'NV VƯỢT CA', 'Giá trị': sum(1 for e in employees if e['current_shifts'] > Config.MAX_SHIFTS)},
            {'Chỉ tiêu': 'FITNESS', 'Giá trị': chromosome.fitness}
        ]
        pd.DataFrame(stats_data).to_excel(writer, sheet_name='THỐNG KÊ', index=False)
    
    return total_staff_assigned

# ============================================
# 9. CHẠY CHƯƠNG TRÌNH
# ============================================
if __name__ == "__main__":
    
    best_chromosome, ai = genetic_algorithm(
        employees=deepcopy(employees),
        shifts=shifts,
        population_size=Config.POPULATION_SIZE,
        generations=Config.GENERATIONS,
        mutation_rate=Config.MUTATION_RATE,
        crossover_rate=Config.CROSSOVER_RATE,
        elite_size=Config.ELITE_SIZE
    )
    
    print("\n" + "=" * 70)
    print("🔍 KIỂM TRA VÀ SỬA LỖI SAU KHI CHẠY...")
    print("=" * 70)
    
    calculate_fitness(best_chromosome, ai.current_params['weights'])
    print(f"\n📊 TRẠNG THÁI TRƯỚC KHI SỬA:")
    print(f"  - Fitness: {best_chromosome.fitness:.0f}")
    print(f"  - Số cảnh báo: {len(best_chromosome.details.get('violations', []))}")
    for v in best_chromosome.details.get('violations', [])[:5]:
        print(f"    ⚠️ {v}")
    
    fixes = final_fix_schedule(best_chromosome, ai)
    
    calculate_fitness(best_chromosome, ai.current_params['weights'])
    
    print(f"\n📊 TRẠNG THÁI SAU KHI SỬA:")
    print(f"  - Fitness: {best_chromosome.fitness:.0f}")
    print(f"  - Số cảnh báo còn lại: {len(best_chromosome.details.get('violations', []))}")
    if best_chromosome.details.get('violations'):
        for v in best_chromosome.details.get('violations', [])[:3]:
            print(f"    ⚠️ {v}")
    else:
        print("  ✅ KHÔNG CÒN CẢNH BÁO!")
    
    output_file = os.path.join(folder_path, f"lich_lam_viec_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")
    total_assigned = export_schedule(best_chromosome, ai, output_file)
    
    print("\n" + "=" * 70)
    print("📊 KẾT QUẢ CUỐI CÙNG SAU KHI AI SỬA LỖI")
    print("=" * 70)
    
    shifts_per_emp = [emp['current_shifts'] for emp in best_chromosome.employees]
    under_5_count = sum(1 for s in shifts_per_emp if s < Config.MIN_SHIFTS)
    over_10_count = sum(1 for s in shifts_per_emp if s > Config.MAX_SHIFTS)
    
    print(f"\n📅 THỐNG KÊ CA:")
    print(f"  - Tổng nhu cầu: {total_staff_needed} lượt")
    print(f"  - Đã xếp: {total_assigned} lượt")
    print(f"  - Tỉ lệ: {total_assigned/total_staff_needed*100:.1f}%")
    
    print(f"\n👥 PHÂN BỔ NHÂN VIÊN:")
    for emp in best_chromosome.employees:
        status = "✅ OK"
        if emp['current_shifts'] < Config.MIN_SHIFTS:
            status = f"❌ THIẾU {Config.MIN_SHIFTS-emp['current_shifts']}"
        elif emp['current_shifts'] > Config.MAX_SHIFTS:
            status = f"❌ VƯỢT {emp['current_shifts']-Config.MAX_SHIFTS}"
        print(f"  {emp['name']}: {emp['current_shifts']} lượt | Ca chính: {len(emp['main_shift_per_day'])} ngày {status}")
    
    print(f"\n📊 TỔNG KẾT:")
    print(f"  - Số NV đủ ca: {len(employees) - under_5_count}")
    print(f"  - Số NV thiếu ca: {under_5_count}")
    print(f"  - Số NV vượt ca: {over_10_count}")
    print(f"  - Fitness: {best_chromosome.fitness:.0f}")
    print(f"  - Số lần AI sửa lỗi: {len(fixes)}")
    
    print("\n📋 QUY TẮC XẾP CA:")
    print("  - ✅ Mỗi nhân viên chỉ được làm 1 ca chính/ngày")
    print("  - ✅ CHO PHÉP: ca chính + ca phụ liên tiếp")
    print("  - ❌ KHÔNG CHO PHÉP: 2 ca chính liên tiếp (cùng ngày hoặc xuyên ngày)")
    print("  - 🔄 Có thể đảo ca giữa các ngày")
    print("=" * 70)
    print(f"\n✅ HOÀN THÀNH! Mở file {output_file} để xem chi tiết.")