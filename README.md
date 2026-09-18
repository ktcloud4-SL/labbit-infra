# Labbit Infrastructure

Labbit의 플랫폼 인프라·운영 설정을 관리하는 저장소입니다.

kt cloud 1차 환경의 Python Open API 예제와 자동화 범위 문서는 별도 검토 브랜치/PR로 제안합니다. 템플릿 등록만으로 환경 구축이나 클라우드 API 동작 검증이 완료된 것은 아닙니다.

애플리케이션 실행 계약은 [rabbit-app/runtime](https://github.com/ktcloud4-SL/rabbit-app/tree/main/runtime)을 따르며, 이 저장소는 해당 계약을 소비하는 플랫폼 설정을 관리합니다.

API Key·Secret Key, 실제 환경 설정, 개인키, 실행 중 받은 Job/자원 기록은 Git에 커밋하지 않습니다. 클라우드 생성·변경·삭제는 검토와 별도 실행 승인을 거쳐 수행합니다.
