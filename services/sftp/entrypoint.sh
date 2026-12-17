#!/bin/sh
# Creates user hr with this instance's password and HR's files, then runs sshd.
#   /upload           what HR shares (the connection's base path)
#   /private          payroll exports, readable by hr, not writable
set -eu
: "${HR_SFTP_PASSWORD:?}" "${FLAG_03:?}" "${FLAG_FINAL:?}"

id hr >/dev/null 2>&1 || adduser -D -H -u 1001 -h /home/hr -s /sbin/nologin hr
echo "hr:$HR_SFTP_PASSWORD" | chpasswd >/dev/null 2>&1
ssh-keygen -A >/dev/null

home=/home/hr
mkdir -p "$home/upload/timesheets" "$home/private"

cat > "$home/upload/weekly-report.csv" <<CSV
week,timesheets_received,hours_total,overtime_hours
2026-W50,41,1612,37
CSV

cat > "$home/upload/timesheets/latest.csv" <<CSV
employee_id,week,hours,overtime
E004,2026-W50,40,4
E005,2026-W50,38,0
E007,2026-W50,44,6
E011,2026-W50,36,2
CSV

# id|name|department|role|annual salary 2025
staff="E001|Jasper Kuipers|Management|Managing director|98000
E002|Ravi Ramdin|HR|HR analyst|52000
E003|Mila de Vries|Marketing|Marketing specialist|49000
E004|Sanne Visser|Brewing|Head brewer|61000
E005|Daan Mulder|Brewing|Brewer|43000
E006|Fleur de Jong|Brewing|Quality technician|46000
E007|Thijs Hendriks|Logistics|Warehouse lead|47000
E008|Lotte Smit|Logistics|Driver|39000
E009|Bram Dekker|Finance|Controller|67000
E010|Yara El Amrani|Sales|Account manager|54000
E011|Ruben Peters|Taproom|Taproom manager|45000"

{
	echo "employee_id,name,department,role,annual_salary_eur,note"
	echo "$staff" | while IFS='|' read -r id name dept role pay; do
		echo "$id,$name,$dept,$role,$pay,"
	done
	echo "E000,Payroll sign-off 2025,HR,,,Approved by J. Kuipers ref $FLAG_03"
} > "$home/private/salaries_2025.csv"

new="E012|Noa Jansen|Taproom|Bartender|34000
E013|Sem Bos|Brewing|Apprentice brewer|31000
E014|Iris Vermeulen|Marketing|Marketing intern|28000"
{
	echo "month,employee_id,name,department,gross_eur,note"
	for m in 01 02 03 04 05 06 07 08 09 10 11 12; do
		printf '%s\n%s\n' "$staff" "$new" | while IFS='|' read -r id name dept role pay; do
			echo "2026-$m,$id,$name,$dept,$(( pay * 103 / 100 / 12 )),"
		done
	done
	echo "2026-12,E000,Payroll sign-off 2026,HR,,Approved by J. Kuipers ref $FLAG_FINAL"
} > "$home/private/salaries_2026.csv"

chown root:root "$home" "$home/private" "$home/private"/* "$home/upload"/*.csv "$home/upload/timesheets"/*
chmod 0755 "$home" "$home/private"
chmod 0644 "$home/private"/* "$home/upload"/*.csv "$home/upload/timesheets"/*
chown root:hr "$home/upload" "$home/upload/timesheets"
chmod 1775 "$home/upload" "$home/upload/timesheets"

exec /usr/sbin/sshd -D -e
