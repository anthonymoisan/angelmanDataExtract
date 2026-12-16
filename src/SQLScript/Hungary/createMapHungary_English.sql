CREATE TABLE T_MapHungary_English (
    id INT PRIMARY KEY AUTO_INCREMENT,
    indexation INT NOT NULL UNIQUE,
    gender VARBINARY(512) NOT NULL,
    genotype VARBINARY(512) NOT NULL,
    city VARBINARY(512) NOT NULL,
    province VARBINARY(512) NOT NULL,
    region VARBINARY(512) NOT NULL,
    regionCode VARBINARY(64) NULL,
    provinceCode VARBINARY(64) NULL,
    postalCode VARBINARY(64) NULL,
    status1 VARCHAR(2) NOT NULL, 
    latitude DECIMAL(9,6) NULL,
    longitude DECIMAL(9,6) NULL,
    age VARBINARY(64) NOT NULL,
    groupAge VARBINARY(512) NOT NULL
);

		
